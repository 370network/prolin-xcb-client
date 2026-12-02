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

## Credits & license
* **[giulio @lsd-cat](https://github.com/lsd-cat)** for writing the original implementation

Original code is licensed under the Apache License, Version 2.0.
