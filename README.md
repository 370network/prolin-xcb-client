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

## Commands
Our environment includes a few helper commands that aren't normally available if you are using the python client directly.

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

## Credits & license
* **[giulio @lsd-cat](https://github.com/lsd-cat)** for writing the original implementation

Original code is licensed under the Apache License, Version 2.0.
