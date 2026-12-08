# prolin-xcb-client
Simple filesystem explorer with upload and download functionality for Prolin OS based PAX devices.
Tested and wotking on the PAX D200 and S920.

The "Xos Communication Bridge" protocol is based on ADB with some custom command and functionalities.

Fork written by lsd-cat, but now with less reliance on Python modules that were related purely to the ADB client base it was based on.

## Usage
These are the recommended steps for using the xcb client outside the toolchain *(recommended when you don't need the whole toolchain)*

* Clone the repo to your machine
* Use these commands if you are on:
  - NixOS: `nix build .`
  - Everywhere else:
  ```bash
  python3 -m venv .
  source ./bin/activate
  python3 -m pip install .
  ```

### Initialize the environment
Proceed with running the following, each time you need to use xcb
```bash
. ./env.sh
```
on all platforms to get the necessary commands and helpers.

## Script output
This is the current script parameter list, it includes additional operations that we didn't translate into commands as their usage is rarely justified for normal usage.
```tsx
paxclient [-h] [-s SERIAL] [-c IP] [-t TIMEOUT] [-r RETRY]

or you can even use

xcb [-h] [-s SERIAL] [-c IP] [-t TIMEOUT] [-r RETRY]
Arguments:
  -h   Shows the help list
  -s   Use a specific serial port for connecting to the device
  -c   Use a specific IP address for connecting to the device
  -t   Sets the timeout interval for operations
  -r   Sets the retry amount count

Operations:
  ls               Return a directory listing of the given path
  pull             Pull a file from the device
  push             Push a file or directory to the device
  logcat           Display logs from the terminal
  forward          Port forwarding from the terminal to your host. Not implemented, please use the original XCB client
  get-state        Prints: offline | bootloader | device
  dump             Creates a dump of all files on the terminal [DEPRECATED]
  reboot           Reboot the device
  devinfo          Fetches terminal devinfo
  disableme        Turns off the XCB service on the terminal
  blink            Blinks the LCD backlight on the terminal
  framebuffer      Takes a screen grab of the device
  env-get          Gets a registry/"environment" property value
  env-set          Sets a registry/"environment" property value
  gettime          Gets time from the terminal
  settime          Sets time from the terminal
  get-usb-mode     Gets the USB mode of the terminal
  set-usb-mode     Sets the USB mode of the terminal. This command is not supported on the xcbd side
  snkey            Something related to the snkey stuff, please help figure it out
  get-maxpayload   Gets the max payload (I assume xcbd payload size?)
  get              A different kind of a pull operation.
  sm2cert          No idea, not implemented in xcbd
  rki              Starts or stops the "lkiservice" on the terminal
  lki              Identical as rki in functionality
  telnet           Start a telnet shell from XCB
  switch-channel   Switch channel (xcb) between "lan" and "usb". This one seems to reliably switch only from USB to LAN
```

## Commands
Our environment also includes a few helper commands that aren't normally available if you are using the python client directly.

### paxreconfigure
In case you plugged your terminal over USB or the IP/hostname changed, run this command to change the XCB settings
```bash
paxreconfigure
```

You will be once again prompted to either write the address of your device.

### paxdeployssh
A handy command to install your public keys from ~/.ssh or from a specified file path
```bash
paxdeployssh 
# or if you want to specify a file as well
paxdeployssh ~/.ssh/id_ed25519.pub
```

### paxpush
Command for pushing files or directories from your host computer to the terminal
- *supports tab autocompletion where available*
```bash
paxpush <local source 1> <local source 2> .. <pax destination>
#eg. paxpush osal_test.c /data/app/MAINAPP/libosal.so
```

### paxpull
Commmand for pulling files or directories from your terminal to your host computer
- *supports tab autocompletion where available*
```bash
paxpull <pax source> [optional: local destination]
#eg. paxpull /usr/lib/libcbinder.so libcbinder.so
```

### paxls
Lists files on your payment terminal
- *supports tab autocompletion where available*
```bash
paxls <pax directory>
#eg. paxls /data/app/MAINAPP
```

### paxdump
Command for dumping the contents of your terminal
```bash
paxdump <dump name> [optional: device path to dump]
#eg. paxdump mydump
```


The resulting dump will be stored in `dumps/<dump name>` inside the working directory.

### paxblink
Command for blinking the LCD backlight on the terminal for as long as the command runs
```bash
paxblink
```

### paxscreenshot
Command for taking a screenshot of the terminal display in the BMP format
```bash
paxscreenshot [optional: filename]
#eg. paxscreenshot my_pax.bmp
#or just use: paxscreenshot
```

### paxsettime
Command for setting the current *(or specified)* time on your terminal
```bash
paxsettime [optional: time in the YYYYMMDDHHMMSS format]
#eg. paxsettime
#or: paxsettime 20771125213700
```

### paxlogcat
Command for displaying logs from the terminal
```bash
paxlogcat
#eg. paxlogcat
```

## Credits & license
* **[giulio @lsd-cat](https://github.com/lsd-cat)** for writing the original implementation

Original code is licensed under the Apache License, Version 2.0.
