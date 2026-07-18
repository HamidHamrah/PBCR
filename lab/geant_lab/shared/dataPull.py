#!/usr/bin/env python3

import os
from pathlib import Path
from subprocess import run
import time

while True:
    Path("/shared/routes/").mkdir(parents=True, exist_ok=True)
    file_ = open("/shared/routes/"+os.environ['HOSTNAME']+".log", "w")
    run("vtysh -c 'sh ip route'", stdout=file_, shell=True)
    time.sleep(15)