#!/bin/sh
# Assemble the static playground site in playground/_site (what GitHub Pages serves):
# index.html + driver.py + the model, assembler and firmware sources, and a file list.
#   sh playground/build.sh && python3 -m http.server -d playground/_site 8000
set -e
cd "$(dirname "$0")"
rm -rf _site
mkdir -p _site/py/pexsim _site/py/pexasm _site/py/firmware _site/py/bench
cp index.html driver.py _site/
cp ../sw/pexsim/*.py _site/py/pexsim/
cp ../sw/pexasm/*.py _site/py/pexasm/
cp ../sw/bench/*.py _site/py/bench/
cp ../sw/firmware/*.pex _site/py/firmware/
(cd _site/py && find . -type f ! -name files.json | sed 's|^\./||' | sort | python3 -c \
  'import json,sys; print(json.dumps([l.strip() for l in sys.stdin]))' > files.json)
# Results of every scenario as shipped, so the page shows output before Python has loaded
(cd _site && python3 -c 'import json, driver
print(json.dumps({"scenarios": json.loads(driver.scenario_list()),
  "usb_boundary": driver.usb_boundary_results(),
  "results": {s["id"]: json.loads(driver.run(s["id"], s["source"], s["data"], s["cycles"]))
              for s in json.loads(driver.scenario_list())}}))' > prerun.json)
rm -rf _site/__pycache__ _site/py/*/__pycache__
echo "built playground/_site ($(find _site -type f | wc -l) files)"
