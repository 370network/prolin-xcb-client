#!/usr/bin/env python3
from xcb_adb import adb_commands
from xcb_adb.usb_exceptions import AdbCommandFailureException
import stat
import os
import time
import json
import argparse
import sys

def init_device(args):
	device = adb_commands.AdbCommands()
	device.ConnectDevice(
		serial_port=args.serial,
		ip=args.ip,
		default_timeout_ms=args.timeout
	)
	return device

def scandir(path, device):
	files = []
	directories = []
	unknowns = []
	result = device.List(path)
	for i in result:
		is_dir = stat.S_ISDIR(i[1])
		if is_dir and i[0].decode('utf-8') in [".", ".."]:
			continue
		if is_dir:
			directories.append(i[0])
		if stat.S_ISREG(i[1]) and ((i[1] & stat.S_IRUSR) or (i[1] & stat.S_IRGRP) or (i[1] & stat.S_IROTH)):
			files.append(i[0])
		else:
			unknowns.append(i[0])
	return files, directories, unknowns

def tree(path, device):
	exclude = ["/proc", "/sys", "/dev"]
	all_files = []
	all_directories = []
	all_unknowns = []
	queue = []
	current = path
	while True:
		files, directories, unknowns = scandir(current, device)
		for file in files:
			all_files.append(current + file.decode('utf-8'))
		for directory in directories:
			current_directory = current + directory.decode('utf-8')
			all_directories.append(current_directory + '/')
			if current_directory not in exclude:
				queue.append(current_directory + '/')
		if not queue:
			break
		current = queue.pop()
		#print(current)

	return all_files, all_directories, all_unknowns

def pull_recursive(device, args, device_path, target):
	if not target.endswith("/"):
		target += "/"
	if not device_path.endswith("/"):
		device_path += "/"
	print("[+] Preparing to pull '{}' into '{}'".format(device_path, target))
	all_files, all_directories, all_unknowns = tree(device_path, device)
	if not os.path.exists(target):
		os.makedirs(target, exist_ok=True)
	if not os.path.isdir(target):
		print("Target is not a directory")
		exit(1)
	for dir in all_directories:
		if dir.startswith(device_path):
			full_dir = dir[len(device_path):]
		else:
			full_dir = dir.lstrip('/')
		download_path = os.path.join(target, full_dir)
		if not os.path.exists(download_path):
			os.makedirs(download_path, exist_ok=True)
	print("[+] Pulling all files")
	for file in all_files:
		time.sleep(0.5)
		if file.startswith(device_path):
			full_file = file[len(device_path):]
		else:
			full_file = file.lstrip('/')
		download_path = os.path.join(target, full_file)
		try:
			if device.Pull(file, download_path):
				print("[+] Downloaded " + file + " -> " + download_path)
			else:
				raise Exception("device.Pull unsuccessful")
		except (ValueError, AdbCommandFailureException):
			print("[-] Failed downloading " + file)
			os.remove(download_path)
			# This sucks but...
			device = None
			time.sleep(5)
			device = init_device(args)
	return all_files, all_directories, all_unknowns

def cmd_pull(device, args, extra_args):
		if len(extra_args) < 1:
			print("Missing args: pull <device source> [optional: local destination]")
			exit(1)
		device_source = extra_args[0]
		if len(extra_args) < 2:
			target = os.path.split(device_source)[-1]
		else:
			target = extra_args[1]
		if os.path.exists(target):
			print("Pull destination '{}' already exists!".format(target))
			exit(1)
		if 0 < len(device.List(device_source)):
			#Is a dir, we gotta do manually
			pull_recursive(device, args, device_source, target)
		else:
			try:
				if device.Pull(device_source, target):
					print("[+] Downloaded " + device_source + " -> " + target)
				else:
					raise Exception("device.Pull unsuccessful")
			except (ValueError, AdbCommandFailureException):
				os.remove(target)
				print("[-] Failed downloading " + device_source)

def cmd_push(device, args, extra_args):
	if len(extra_args) < 2:
		print("Missing args: push <local source 1> <local source 2> ... <device destination>")
		exit(1)

	#Iterate all args except last one for sources
	for source_root in extra_args[:-1]:
		destination_root = extra_args[-1]
		if os.path.isdir(source_root):
			# We need to send each file individually, the device will create the intermediate dirs
			if not source_root.endswith("/"):
				source_root += "/"
			if not destination_root.endswith("/"):
				destination_root += "/"
			# Add the dir we are sending at the end of dest root
			destination_root += os.path.split(os.path.dirname(source_root))[-1] + "/"
			for (dirpath, dirs, files) in os.walk(source_root, topdown=True):
				if not dirpath.endswith("/"):
					dirpath += "/"
				dest_path = destination_root + dirpath.replace(source_root, "")
				if not dest_path.endswith("/"):
					dest_path += "/"
				for file in files:
					source_file = dirpath + file
					dest_file = dest_path + file
					try:
						print("[+] Uploading " + source_file + " -> " + dest_file)
						device.Push(source_file, dest_file)
					except:
						print("[-] Failed, retrying...")
						# This sucks but...
						device = None
						time.sleep(5)
						device = init_device(args)
						device.Push(source_file, dest_file)
		else:
			#Destination is a dir, append file name otherwise thinks we are creating a file with same path as dir
			if 0 < len(device.List(destination_root)):
				if not destination_root.endswith("/"):
					destination_root += "/"
				destination_root += os.path.split(source_root)[-1]
			print("[+] Uploading " + source_root + " -> " + destination_root)
			device.Push(source_root, destination_root)

def cmd_dump(device, args, extra_args):
	if len(extra_args) < 1:
		print("dump <dump name> [optional:  device path to dump]")
		exit(1)
	name = extra_args[0]
	target = "dumps/" + name + '/'
	device_path = "/"
	if len(extra_args) > 1:
		device_path = extra_args[1]
	all_files, all_directories, all_unknowns = pull_recursive(device, args, device_path, target)
	print("[+] Saving lists")
	with open(target + 'files.txt', 'w') as f:
		f.write(json.dumps(all_files))
	with open(target + 'directories.txt', 'w') as f:
		f.write(json.dumps(all_directories))
	with open(target + 'unknowns.txt', 'w') as f:
		f.write(json.dumps(all_unknowns))

def handle_command(args, extra_args):
	device = init_device(args)
	command = args.command
	if command == 'ls':
		if len(extra_args) < 1:
			print("Missing args: ls <device path>")
			exit(1)
		root = device.List(extra_args[0])
		for i in root:
			print(i[0].decode('utf-8') + ' Perm: ' + str(oct(i[1])) + ' Size: ' + str(i[2]))

	elif command == 'pull':
		cmd_pull(device, args, extra_args)

	elif command == 'push':
		cmd_push(device, args, extra_args)

	elif command == 'logcat':
		logcat = device.Logcat(options=extra_args)
		for line in logcat:
			print(line)
	
	elif command == 'devinfo':
		devinfo = device.Devinfo()
		print(devinfo)

	elif command == 'disableme':
		device.Disableme()

	elif command == 'blink':
		device.Blink()
		
	elif command == 'framebuffer':
		device.Framebuffer(options=extra_args)
		
	elif command == 'env-get':
		device.Envget(options=extra_args)
		
	elif command == 'env-set':
		device.Envset(options=extra_args)
		
	elif command == 'gettime':
		device.Gettime(options=extra_args)
		
	elif command == 'settime':
		device.Settime(options=extra_args)
		
	elif command == 'get-usb-mode':
		device.GetUSBmode(options=extra_args)
		
	elif command == 'set-usb-mode':
		device.SetUSBmode(options=extra_args)
		
	elif command == 'snkey':
		device.Snkey(options=extra_args)
		
	elif command == 'get-maxpayload':
		device.GetMaxpayload(options=extra_args)
	
	elif command == 'sm2cert':
		device.Sm2cert(options=extra_args)
		
	elif command == 'rki':
		device.Rki(options=extra_args)
		
	elif command == 'lki':
		device.Lki(options=extra_args)
		
	elif command == 'telnetd':
		device.Telnetd(options=extra_args)
		
	elif command == 'switch-channel':
		device.Switchchannel(options=extra_args)
		
	elif command == 'get':
		device.Get(options=extra_args)

	elif command == 'get-state':
		state = device.GetState()
		if state == None:
			print("No state value returned")
		else:
			print("State: '{}'".format(str(state, 'utf-8')))

	elif command == 'forward':
		print("Error: For port forwarding (ie: for gdbserver) use the original XCB client. xcb.exe connect com:COM12; xcb.exe forward tcp:2020 tcp:2020")
		print("The protocol for port forwarding should be ADB compatible. However python-adb doesn't support it as of now")

	elif command == 'dump':
		cmd_dump(device, args, extra_args)

	elif command == 'reboot':
		device.Reboot(extra_args[0] if len(extra_args) else "")

	else:
		print("Error: Unknown command! {}".format(command))
		exit(1)

	device.Close()
	device = None

def main():
	parser = argparse.ArgumentParser(description='Prolin XCB client')
	parser.add_argument('-s', "--serial", dest="serial", help="Device serial line to use, like /dev/ttyACM0")
	parser.add_argument('-c', "--ip", dest="ip", help="Device network address to connect, like 192.168.43.168:5555")
	parser.add_argument('-t', "--timeout", type=int, default=None, dest="timeout", help="Connection timeout in ms")
	parser.add_argument('-r', "--retry", type=int, default=5, dest="retry", help="How many connections retries to attempt")
	parser.add_argument("command", choices=[
		"ls", "pull", "push", "logcat", "forward",
		"get-state", "dump", "reboot", "devinfo",
		"disableme", "blink", "framebuffer", "env-get",
		"env-set", "gettime", "settime", "get-usb-mode",
		"set-usb-mode", "snkey", "get-maxpayload", "get",
		"sm2cert", "rki", "lki", "telnetd", "switch-channel"
	], help="What command to run")
	args, extra_args = parser.parse_known_args()

	# Load from ENV if any
	if args.ip is None and "PAX_CLIENT_IP" in os.environ:
		args.ip = os.environ["PAX_CLIENT_IP"]
	if args.serial is None and "PAX_CLIENT_SERIAL" in os.environ:
		args.serial = os.environ["PAX_CLIENT_SERIAL"]

	# Handle ip arg
	if args.ip is not None:
		if ":" not in args.ip:
			args.ip += ":5555"

	# Check if any or both are set
	if args.serial is None and args.ip is None:
		print("Error: Please provide serial or network address of device to connect")
		exit(1)
	if args.serial is not None and args.ip is not None:
		print("Error: Please only provide serial or network address to connect, not both")
		exit(1)

	attempts = args.retry
	while True:
		try:
			handle_command(args, extra_args)
			break
		except ConnectionError as e:
			if 0 < attempts:
				print("[!] Got connection error, attempts left: {}".format(attempts))
				attempts -= 1
				time.sleep(5)
			else:
				raise e
		except Exception as e:
			if len(e.args) == 1 and isinstance(e.args[0], (bytes, bytearray)):
				reason = e.args[0].decode("utf-8", errors="replace").strip()
			else:
				reason = str(e).strip()
			reason = reason or type(e).__name__
			print(f"[!] {type(e).__name__}: {reason}")
			exit(1)

if __name__ == '__main__':
	main()
