"""Run the two-way sync between <project>/parts/*.json and Live from the command line (run it in the project folder).
usage: sync.py [status]      (status: only report, change nothing)"""
import sys, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server
print(json.dumps(server.part_status() if sys.argv[1:] == ["status"] else server.parts_sync(), indent=1))
