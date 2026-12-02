# Copyright 2014 Google Inc. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""A libusb1-based ADB reimplementation.

ADB was giving us trouble with its client/server architecture, which is great
for users and developers, but not so great for reliable scripting. This will
allow us to more easily catch errors as Python exceptions instead of checking
random exit codes, and all the other great benefits from not going through
subprocess and a network socket.

All timeouts are in milliseconds.
"""

import io
import os
import socket
import posixpath
import re
import struct
from datetime import datetime
import threading
import sys

from xcb_adb import adb_protocol
from xcb_adb import common
from xcb_adb import filesync_protocol

# From adb.h
CLASS = 0xFF
SUBCLASS = 0x42
PROTOCOL = 0x01
# pylint: disable=invalid-name
DeviceIsAvailable = common.InterfaceMatcher(CLASS, SUBCLASS, PROTOCOL)

try:
    # Imported locally to keep compatibility with previous code.
    from xcb_adb.sign_m2crypto import M2CryptoSigner
except ImportError:
    # Ignore this error when M2Crypto is not installed, there are other options.
    pass


class AdbCommands(object):
    """Exposes adb-like methods for use.

    Some methods are more-pythonic and/or have more options.
    """
    protocol_handler = adb_protocol.AdbMessage
    filesync_handler = filesync_protocol.FilesyncProtocol

    def __init__(self):

        self.__reset()

    def __reset(self):
        self.build_props = None
        self._handle = None
        self._device_state = None

        # Connection table tracks each open AdbConnection objects per service type for program functions
        # that choose to persist an AdbConnection object for their functionality, using
        # self._get_service_connection
        self._service_connections = {}

    def _get_service_connection(self, service, service_command=None, create=True, timeout_ms=None):
        """
        Based on the service, get the AdbConnection for that service or create one if it doesnt exist

        :param service:
        :param service_command: Additional service parameters to append
        :param create: If False, dont create a connection if it does not exist
        :return:
        """

        connection = self._service_connections.get(service, None)

        if connection:
            return connection

        if not connection and not create:
            return None

        if service_command:
            destination_str = b'%s:%s' % (service, service_command)
        else:
            destination_str = service

        connection = self.protocol_handler.Open(
            self._handle, destination=destination_str, timeout_ms=timeout_ms)

        self._service_connections.update({service: connection})

        return connection

    def ConnectDevice(self, port_path=None, serial=None, ip=None, serial_port=None, default_timeout_ms=None, **kwargs):
        """Convenience function to setup a transport handle for the adb device from
             usb path or serial then connect to it.

        Args:
          port_path: The filename of usb port to use.
          serial: The serial number of the device to use.
          default_timeout_ms: The default timeout in milliseconds to use.
          kwargs: handle: Device handle to use (instance of common.TcpHandle or common.UsbHandle)
                  banner: Connection banner to pass to the remote device
                  rsa_keys: List of AuthSigner subclass instances to be used for
                      authentication. The device can either accept one of these via the Sign
                      method, or we will send the result of GetPublicKey from the first one
                      if the device doesn't accept any of them.
                  auth_timeout_ms: Timeout to wait for when sending a new public key. This
                      is only relevant when we send a new public key. The device shows a
                      dialog and this timeout is how long to wait for that dialog. If used
                      in automation, this should be low to catch such a case as a failure
                      quickly; while in interactive settings it should be high to allow
                      users to accept the dialog. We default to automation here, so it's low
                      by default.

        If serial specifies a TCP address:port, then a TCP connection is
        used instead of a USB connection.
        """

        # If there isnt a handle override (used by tests), build one here
        if 'handle' in kwargs:
            self._handle = kwargs.pop('handle')
        else:
            # if necessary, convert serial to a unicode string
            if isinstance(serial, (bytes, bytearray)):
                serial = serial.decode('utf-8')

            if ip is not None:
                self._handle = common.TcpHandle(ip, timeout_ms=default_timeout_ms)
            elif serial_port is not None:
                self._handle = common.SerialHandle(serial_port, timeout_ms=default_timeout_ms)

        self._Connect(**kwargs)

        return self

    def Close(self):
        for conn in list(self._service_connections.values()):
            if conn:
                try:
                    conn.Close()
                except:
                    pass

        if self._handle:
            self._handle.Close()

        self.__reset()

    def _Connect(self, banner=None, **kwargs):
        """Connect to the device.

        Args:
          banner: See protocol_handler.Connect.
          **kwargs: See protocol_handler.Connect and adb_commands.ConnectDevice for kwargs.
               Includes handle, rsa_keys, and auth_timeout_ms.
        Returns:
          An instance of this class if the device connected successfully.
        """

        if not banner:
            banner = socket.gethostname().encode()

        conn_str = self.protocol_handler.Connect(self._handle, banner=banner, **kwargs)

        # Remove banner and colons after device state (state::banner)
        parts = conn_str.split(b'::')
        self._device_state = parts[0]

        # Break out the build prop info
        self.build_props = str(parts[1].split(b';'))

        return True

    @classmethod
    def Devices(cls):
        """Get a generator of UsbHandle for devices available."""
        return common.UsbHandle.FindDevices(DeviceIsAvailable)

    def GetState(self):
        return self._device_state

    def Install(self, apk_path, destination_dir='', replace_existing=True,
                grant_permissions=False, timeout_ms=None, transfer_progress_callback=None):
        """Install an apk to the device.

        Doesn't support verifier file, instead allows destination directory to be
        overridden.

        Args:
          apk_path: Local path to apk to install.
          destination_dir: Optional destination directory. Use /system/app/ for
            persistent applications.
          replace_existing: whether to replace existing application
          grant_permissions: If True, grant all permissions to the app specified in its manifest
          timeout_ms: Expected timeout for pushing and installing.
          transfer_progress_callback: callback method that accepts filename, bytes_written and total_bytes of APK transfer

        Returns:
          The pm install output.
        """
        if not destination_dir:
            destination_dir = '/data/local/tmp/'
        basename = os.path.basename(apk_path)
        destination_path = posixpath.join(destination_dir, basename)
        self.Push(apk_path, destination_path, timeout_ms=timeout_ms, progress_callback=transfer_progress_callback)

        cmd = ['pm install']
        if grant_permissions:
            cmd.append('-g')
        if replace_existing:
            cmd.append('-r')
        cmd.append('"{}"'.format(destination_path))

        ret = self.Shell(' '.join(cmd), timeout_ms=timeout_ms)

        # Remove the apk
        rm_cmd = ['rm', destination_path]
        rmret = self.Shell(' '.join(rm_cmd), timeout_ms=timeout_ms)

        return ret

    def Uninstall(self, package_name, keep_data=False, timeout_ms=None):
        """Removes a package from the device.

        Args:
          package_name: Package name of target package.
          keep_data: whether to keep the data and cache directories
          timeout_ms: Expected timeout for pushing and installing.

        Returns:
          The pm uninstall output.
        """
        cmd = ['pm uninstall']
        if keep_data:
            cmd.append('-k')
        cmd.append('"%s"' % package_name)

        return self.Shell(' '.join(cmd), timeout_ms=timeout_ms)

    def Push(self, source_file, device_filename, mtime='0', timeout_ms=None, progress_callback=None, st_mode=None):
        """Push a file or directory to the device.

        Args:
          source_file: Either a filename, a directory or file-like object to push to
                       the device.
          device_filename: Destination on the device to write to.
          mtime: Optional, modification time to set on the file.
          timeout_ms: Expected timeout for any part of the push.
          st_mode: stat mode for filename
          progress_callback: callback method that accepts filename, bytes_written and total_bytes,
                             total_bytes will be -1 for file-like objects
        """

        if isinstance(source_file, str):
            #We can't push directories as is, each file must be sent separately by walking the tree
            if os.path.isdir(source_file):
            	raise ValueError("Attempted to push a directory! {}".format(source_file))
            source_file = open(source_file, "rb")

        with source_file:
            connection = self.protocol_handler.Open(
                self._handle, destination=b'installer:', timeout_ms=timeout_ms)
            kwargs={}
            if st_mode is not None:
                kwargs['st_mode'] = st_mode
            self.filesync_handler.Push(connection, source_file, device_filename,
                                       mtime=int(mtime), progress_callback=progress_callback, **kwargs)
            connection.Close()

    def Pull(self, device_filename, dest_file=None, timeout_ms=None, progress_callback=None):
        """Pull a file from the device.

        Args:
          device_filename: Filename on the device to pull.
          dest_file: If set, a filename or writable file-like object.
          timeout_ms: Expected timeout for any part of the pull.
          progress_callback: callback method that accepts filename, bytes_written and total_bytes,
                             total_bytes will be -1 for file-like objects

        Returns:
          The file data if dest_file is not set. Otherwise, True if the destination file exists
        """
        if not dest_file:
            dest_file = io.BytesIO()
        elif isinstance(dest_file, str):
            dest_file = open(dest_file, 'wb')
        elif isinstance(dest_file, file):
            pass
        else:
            raise ValueError("destfile is of unknown type")

        conn = self.protocol_handler.Open(
            self._handle, destination=b'installer:', timeout_ms=timeout_ms)

        self.filesync_handler.Pull(conn, device_filename, dest_file, progress_callback)

        conn.Close()
        if isinstance(dest_file, io.BytesIO):
            return dest_file.getvalue()
        else:
            dest_file.close()
            if hasattr(dest_file, 'name'):
                return os.path.exists(dest_file.name)
            # We don't know what the path is, so we just assume it exists.
            return True

    def Stat(self, device_filename):
        """Get a file's stat() information."""
        connection = self.protocol_handler.Open(self._handle, destination=b'installer:')
        mode, size, mtime = self.filesync_handler.Stat(
            connection, device_filename)
        connection.Close()
        return mode, size, mtime

    def List(self, device_path):
        """Return a directory listing of the given path.

        Args:
          device_path: Directory to list.
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'installer:')
        listing = self.filesync_handler.List(connection, device_path)
        connection.Close()
        return listing

    def Reboot(self, destination=''):
        """Reboot the device.

        Args:
          destination: Specify 'bootloader' for fastboot.
        """
        try:
            self.protocol_handler.Command(self._handle, service=b'reboot', command=destination, timeout_ms=1500)
        except:
            pass

    def Remount(self):
        """Remount / as read-write."""
        return self.protocol_handler.Command(self._handle, service=b'remount')

    def Root(self):
        """Restart adbd as root on the device."""
        return self.protocol_handler.Command(self._handle, service=b'root')

    def EnableVerity(self):
        """Re-enable dm-verity checking on userdebug builds"""
        return self.protocol_handler.Command(self._handle, service=b'enable-verity')

    def DisableVerity(self):
        """Disable dm-verity checking on userdebug builds"""
        return self.protocol_handler.Command(self._handle, service=b'disable-verity')

    def Shell(self, command, timeout_ms=None):
        """Run command on the device, returning the output.

        Args:
          command: Shell command to run
          timeout_ms: Maximum time to allow the command to run.
        """
        return self.protocol_handler.Command(
            self._handle, service=b'shell', command=command,
            timeout_ms=timeout_ms)

    def StreamingShell(self, command, timeout_ms=None):
        """Run command on the device, yielding each line of output.

        Args:
          command: Command to run on the target.
          timeout_ms: Maximum time to allow the command to run.

        Yields:
          The responses from the shell command.
        """
        return self.protocol_handler.StreamingCommand(
            self._handle, service=b'shell', command=command,
            timeout_ms=timeout_ms)

    def Logcat(self, options, timeout_ms=None):
        """Run 'shell logcat' and stream the output to stdout.

        Args:
          options: Arguments to pass to 'logcat'.
          timeout_ms: Maximum time to allow the command to run.
        """
        connection = self.protocol_handler.Open(self._handle, destination=b"logcat:",timeout_ms=timeout_ms)
        arguments = b' '
        if options:
        	arguments += str(options[0]).encode("utf-8")
        connection.Write(arguments)
        
        for chunk in connection.ReadUntilClose():
            if not chunk:
                continue
            yield chunk.decode("utf-8", errors="replace").strip()
            
        
    def Devinfo(self, timeout_ms=None):
        """ Fetches terminal devinfo
        """
        return self.protocol_handler.Command(self._handle, service=b'devinfo')

    def Disableme(self, timeout_ms=None):
        """ Turns off the XCB service on the terminal
        """
        return self.protocol_handler.Command(self._handle, service=b'disableme')

    def Blink(self, timeout_ms=None):
        """ Blinks the LCD backlight on the terminal
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'blink:', timeout_ms=timeout_ms)
        
        #we need to use ReadUntil instead of ReadUntilClose because the command realistically
        #closes instantly, xcb segfaults and the while loop that makes the brightness change dies along with it
        reply = b"".join(connection.ReadUntil())
        print (reply.decode("utf-8", errors="replace"))

    def Framebuffer(self, options, timeout_ms=None):
        """ Takes a screen grab of the device
        """
        data = self.protocol_handler.StreamingCommandNoDecode(self._handle, service=b"framebuffer")
        if not data:
            return False
        raw_data = b"".join(data)
        
        #bmp 565 handling
        width, height = struct.unpack_from("<II", raw_data, offset=12)
        print(f"[*] Resolution: {width}x{height}")
		
        row_stride = width * 2
        row_padding = (4 - row_stride % 4) % 4
        padded_row_stride = row_stride + row_padding
        image_size = padded_row_stride * height
        file_size = 66 + image_size
        
        bmp_file_header = struct.pack("<2sIHHI", b"BM", file_size, 0, 0, 66)
        bmp_info_header = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 16, 3, image_size, 0, 0, 0, 0,)
        rgb565_masks = struct.pack("<III", 0xF800, 0x07E0, 0x001F)

        bmp_data = bytearray(bmp_file_header + bmp_info_header + rgb565_masks)
        for row in range(height):
            start = row * row_stride
            bmp_data.extend(raw_data[52:52+(width*height*2)][start:start+row_stride])
		
        #do path and write                    
        if options:
            dest_file = open(options[0], "wb")
        else:
            pattern = re.compile(r"^screenshot_(\d+)\.bmp$")
            max_index = 0
            for entry in os.listdir("."):
                if os.path.isfile(entry):
                    match = pattern.match(entry)
                    if match:
                        max_index = max(max_index, int(match.group(1)))
        
            dest_file = open(f"screenshot_{max_index + 1}.bmp", "wb")
        
        dest_file.write(bmp_data)
        print(f"[+] Framebuffer grabbed as {dest_file.name}")
        return True

    def Envget(self, options, timeout_ms=None):
        """ Gets a registry/"environment" property value
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'env-get:', timeout_ms=timeout_ms)
        key = b' '
        if options:
        	key += str(options[0]).encode("utf-8")
        connection.Write(key)
        
        reply = b"".join(connection.ReadUntilClose())
        print(reply.decode("utf-8", errors="replace"))

    def Envset(self, options, timeout_ms=None):
        """ Sets a registry/"environment" property value
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'env-set:', timeout_ms=timeout_ms)
        key = b''
        val = b''
        if options:
        	key += str(options[0]).encode("utf-8")
        	val += str(options[1]).encode("utf-8")
        packet = (bytes([len(key)]) + key + bytes([len(val)]) + val)
        connection.Write(packet)

        reply = b"".join(connection.ReadUntilClose())
        print (reply.decode("utf-8", errors="replace"))

    def Gettime(self, options, timeout_ms=None):
        """ Gets time from the terminal
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'gettime:', timeout_ms=timeout_ms)
        
        reply = b"".join(connection.ReadUntilClose())
        print (reply.decode("utf-8", errors="replace"))
        
    def Settime(self, options, timeout_ms=None):
        """ Sets time on the terminal
        	uses YYYYMMDDHHMMSS<optional timezone?> as the format on the payload
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'settime:', timeout_ms=timeout_ms)
        timeobj = datetime.now()
        time = timeobj.strftime("%Y%m%d%H%M%S").encode("utf-8")
        if options:
            time = options[0].encode("utf-8")
        print(f"[*] Setting time to: {time.decode('utf-8')}")
        connection.Write(time)
        
        reply = b"".join(connection.ReadUntilClose())
        print (reply.decode("utf-8", errors="replace").strip())

    def GetUSBmode(self, options, timeout_ms=None):
        """ Gets the USB mode of the terminal
        	0: "Default", 1: "POSVCOM New ID", 2: "CDC Mode" ???
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'get-usb-mode:', timeout_ms=timeout_ms)
        
        reply = b"".join(connection.ReadUntilClose())
        print (reply.decode("utf-8", errors="replace").strip())
        
    def SetUSBmode(self, options, timeout_ms=None):
        """ Would sets the USB mode of the terminal if the command was supported on the xcbd side
        	0: "Default", 1: "POSVCOM New ID", 2: "CDC Mode"
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'set-usb-mode:', timeout_ms=timeout_ms)
        
        reply = b"".join(connection.ReadUntilClose())
        print(reply.decode("utf-8", errors="replace").strip())
        
    def Snkey(self, options, timeout_ms=None):
        """ snkey_service something something, requires an option parameter
        	"get-state", "set-state" or "export"
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'snkey:', timeout_ms=timeout_ms)
        option = b' '
        if options:
        	option = str(options[0]).encode("utf-8")
        connection.Write(option)
        
        state = b' '
        if options:
        	if options[0] == "set-state":
        		if len(options) == 1:
        		    print("[!] Missing value for set-state!")
        		    return
        		else:
        		    state = str(options[1]).encode("utf-8")
        		connection.Write(state)
        
        reply = b"".join(connection.ReadUntilClose())
        print(reply.decode("utf-8", errors="replace"))
        
    def GetMaxpayload(self, options, timeout_ms=None):
        """ Gets the max payload (I assume xcbd payload size?)
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'get-maxpayload:', timeout_ms=timeout_ms)
        
        reply = b"".join(connection.ReadUntilClose())
        print (reply.decode("utf-8", errors="replace").strip())

    def Sm2cert(self, options, timeout_ms=None):
        """ No idea, not implemented in xcbd
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'sm2cert:', timeout_ms=timeout_ms)
        
        reply = b"".join(connection.ReadUntilClose())
        print (reply.decode("utf-8", errors="replace").strip())

    def Rki(self, options, timeout_ms=None):
        """ rki "lkiservice" start/stop function
        	use srv-start or srv-stop
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'rki:', timeout_ms=timeout_ms)
        key = b' '
        if options:
        	key = str(options[0]).encode("utf-8")
        connection.Write(key)
        
        reply = b"".join(connection.ReadUntilClose())
        print(reply.decode("utf-8", errors="replace").strip())

    def Lki(self, options, timeout_ms=None):
        """ lki "lkiservice" start/stop function
        	use srv-start or srv-stop
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'lki:', timeout_ms=timeout_ms)
        key = b' '
        if options:
        	key = str(options[0]).encode("utf-8")
        connection.Write(key)
        
        reply = b"".join(connection.ReadUntilClose())
        print(reply.decode("utf-8", errors="replace").strip())
        
    def Telnetd(self, options, timeout_ms=None):
        """ Start telnet shell from XCB
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'telnetd:', timeout_ms=timeout_ms)
        stop_event = threading.Event()

        def _reader():
            try:
                for chunk in connection.ReadUntilClose():
                    sys.stdout.buffer.write(chunk)
                    sys.stdout.buffer.flush()
            except Exception as exc:
                print(f"\n[!] Error: {exc}")
    
        reader_thread = threading.Thread(target=_reader, daemon=True)
        reader_thread.start()
    
        try:
            while not stop_event.is_set():
                line = sys.stdin.buffer.readline()
                if not line:
                    break
                connection.Write(line)
        except KeyboardInterrupt:
            pass

    def Switchchannel(self, options, timeout_ms=None):
        """ Switch channel (xcb) between "lan" and "usb"
        	This one seems to reliably switch only from USB to LAN 
        """
        connection = self.protocol_handler.Open(self._handle, destination=b'switch-channel:', timeout_ms=timeout_ms)
        key = b' '
        if options:
             key = str(options[0]).encode("ascii")
        connection.Write(key)
        
        reply = b"".join(connection.ReadUntilClose())
        print(reply.decode("utf-8", errors="replace").strip())
        
    def Get(self, options, timeout_ms=None):
        """ the other pull function, which is not part of the installer command
        """
        if not options:
            print("[!] No remote path supplied!")
            return
        else:
            connection = self.protocol_handler.Open(self._handle, destination=b'get:', timeout_ms=timeout_ms)
            path = str(options[0]).encode("utf-8")
            connection.Write(struct.pack("<I", len(path)))
            connection.Write(path)
            
            reply = b"".join(connection.ReadUntilClose())
            print(reply.decode("utf-8", errors="replace").strip())

    def InteractiveShell(self, cmd=None, strip_cmd=True, delim=None, strip_delim=True):
        """Get stdout from the currently open interactive shell and optionally run a command
            on the device, returning all output.

        Args:
          cmd: Optional. Command to run on the target.
          strip_cmd: Optional (default True). Strip command name from stdout.
          delim: Optional. Delimiter to look for in the output to know when to stop expecting more output
          (usually the shell prompt)
          strip_delim: Optional (default True): Strip the provided delimiter from the output

        Returns:
          The stdout from the shell command.
        """
        conn = self._get_service_connection(b'shell:')

        return self.protocol_handler.InteractiveShellCommand(
            conn, cmd=cmd, strip_cmd=strip_cmd,
            delim=delim, strip_delim=strip_delim)
