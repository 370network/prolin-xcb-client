#!/usr/bin/env python

from setuptools import setup, find_packages

setup(
	name="prolin-xcb-client",
	version="1.0",
	package_dir={"": "src"},
	packages=find_packages(where="src"),
	py_modules=["main"],
	install_requires=[
		"pyserial",
	],
	entry_points={
		'console_scripts': ['paxclient=main:main', 'xcb=main:main'],
	}
)
