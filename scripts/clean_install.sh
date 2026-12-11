set -eu
root=$(pwd)
sandbox=$(mktemp -d)
trap 'rm -rf "$sandbox"' EXIT
unset PYTHONPATH
python3 -m venv "$sandbox/env"
. "$sandbox/env/bin/activate"
cd "$sandbox"
python -m pip install --no-index "$root"/dist/*.whl
python -m pip check
python -c 'import labschool,sys; print(sys.version); assert "site-packages" in labschool.__file__'
cp -R "$root/data" "$root/tests" "$root/scripts" "$root/examples" .
python -m unittest discover -q
labschool import data/lecture.jsonl --assignments data/assignments.json
labschool batch data/submissions.jsonl --assignments data/assignments.json > batch.json
python -c 'import json; assert [j["status"] for j in json.load(open("batch.json"))["jobs"]] == ["succeeded"]*2'
python scripts/demo.py > demo.json
python -c 'import json; r=json.load(open("demo.json")); print(r["diagnostics"]["statuses"]);print([x["outcome"] for x in r["student"]["decisions"]])'
