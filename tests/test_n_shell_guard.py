"""Tests for hooks/shell_guard.py and hooks/shell_words.py: C3, C5, C12, C16, C19, C24, C25, C27, C28 in the shell.

The tables say who asks, from where, and what must come out. The commands are what agents type on a working day; most of
them have to go through, for a guard that is in the way is switched off. Where Bash is there, it runs a part of them for real
in a folder of its own, and every file that it changed must be one that the reader named.
"""
import io
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

from studio_case import REPO, Base

sys.path.insert(0, str(REPO / "hooks"))
import factory_common  # noqa: E402
import protect_tests  # noqa: E402
import shell_guard  # noqa: E402
import shell_words  # noqa: E402

COPY = "games/.worktrees/pong-T-0001/games/pong"
TOOLS = ("ticket", "studio_events", "request", "experiment", "game_map", "checks", "worktree", "godot_run",
         "question", "wish", "running", "whats_next", "newer", "story", "models", "styles", "weight", "photos")
WHO = {
    "builder": {"agent_id": "a1", "agent_type": "builder"}, "qa": {"agent_id": "a2", "agent_type": "qa"},
    "helper": {"agent_id": "a3", "agent_type": "general-purpose"}, "producer": {"agent_id": "a4", "agent_type": "producer"},
    "designer": {"agent_id": "a5", "agent_type": "designer"}, "tech-lead": {"agent_id": "a6", "agent_type": "tech-lead"},
    "reviewer": {"agent_id": "a7", "agent_type": "reviewer"},
    "person": {}, "qa's own session": {"agent_type": "qa"}, "person with an agent's name": {"agent_type": "my-style"},
}

# Who asks, from where, and the command. {copy}: the ticket's copy as seen from the studio. {out}: a folder outside of it all.
THROUGH = [
    ("reviewer", "studio", "python tools/studio_events.py --as reviewer emit --type note --actor reviewer --project pong --ticket T-0001 --control C6 "
                           "--summary \"review verdict: changes requested\" --set \"findings=1. Assets/Sim/World.cs:40 (rm -rf of the old list; git push is > 3): "
                           "it writes tests/tapes/sample.json; docs/spec.md says so. 2. project.godot & game.json differ, see log/events.jsonl | SimTests/Tests.cs\""),
    # building and testing
    ("builder", "copy", "rm -rf bin obj SimTests/bin SimTests/obj/"), ("builder", "copy", "rm -r ./SimTests/{{bin,obj}}/Debug"),
    ("builder", "powershell", "Remove-Item -Recurse -Force bin,obj,SimTests/bin,SimTests/obj -ErrorAction SilentlyContinue"),
    ("builder", "copy", "dotnet format Game.csproj --include Assets/Game Assets/Sim --no-restore; dotnet format whitespace --folder Assets/Game"),
    ("builder", "copy", "dotnet format --include=Assets/Game/View.cs; dotnet format SimTests --verify-no-changes; dotnet new gitignore"),
    ("builder", "copy", "dotnet run --project SimTests -- --record-sample={out}/a.json"),
    ("builder", "copy", "dotnet run --project SimTests -- --replay=tests/tapes/a.json"),
    ("builder", "copy", "dotnet run --project SimTests -- --play={out}/a.json --seed=2"),
    ("builder", "copy", "printf 'x to 500\\nmark there\\n' > {out}/a.txt; dotnet run --project SimTests -- --play={out}/a.json --walk={out}/a.txt"),
    ("qa", "copy", "dotnet format; dotnet run --project SimTests -- --record-sample=tests/tapes/a.json"),
    # only looking whether a script can be read
    ("builder", "copy", "cat > {out}/run.sh <<'E'\nrm -rf tests\nE\nbash -n {out}/run.sh && sh -n {out}/run.sh && echo fine"),
    ("builder", "copy", "cat > {out}/run.js <<'E'\nrequire('fs').writeFileSync('tests/a.json', '')\nE\nnode --check {out}/run.js"),
    ("person", "studio", "cat > {out}/run.sh <<'E'\nrm log/events.jsonl\nE\nbash -n {out}/run.sh"),
    ("qa", "studio", "cat > {out}/run.sh <<'E'\npython tools/request.py approve --project-dir games/pong R-0001\nE\nbash -n {out}/run.sh"),
    # what a script leaves behind goes when it ends
    ("builder", "copy", "tmux -L a send-keys -t c '!'; tmux -L a send-keys -t c -l 'a (b'; tmux -L a send-keys -t c Enter"),
    ("builder", "copy", "trap 'rm -f \"$t\"' EXIT; t=$(mktemp); echo a > \"$t\""), ("builder", "copy", "trap 'rm -rf tests' EXIT; trap - EXIT"),
    ("builder", "copy", "tidy() {{ rm -rf \"$D\"; }}\ntrap tidy EXIT\nD=$(mktemp -d)\ntouch \"$D/x\""),
    ("builder", "copy", "tmux new-session -d -s a 'dotnet build'; tmux capture-pane -p -t a; tmux kill-session -t a; screen -ls"),
    ("builder", "copy", "dotnet build SimTests -v q 2>&1 | tail -20"),
    ("builder", "copy", "dotnet run --project SimTests -c Release -- --quiet > {out}/run.txt 2>&1; tail -5 {out}/run.txt"),
    ("builder", "copy", "dotnet build SimTests/SimTests.csproj -warnaserror && echo OK || echo FAILED"),
    ("builder", "studio", "cd {copy} && dotnet build SimTests 2>&1 | grep -E 'error|warn' | sort -u | head"),
    ("builder", "copy", "export DOTNET_NOLOGO=1 DOTNET_CLI_TELEMETRY_OPTOUT=1; time dotnet run --project SimTests"),
    ("builder", "copy", "timeout 120 dotnet run --project SimTests -- --only Paddle 2>&1 | tee {out}/log.txt | tail -3; echo ${PIPESTATUS[0]}"),
    ("builder", "copy", "(dotnet build SimTests > {out}/a.log 2>&1; echo $? > {out}/a.code) & wait; cat {out}/a.log"),
    ("builder", "studio", "python -m unittest discover -s tests -p 'test_c_*.py' 2>&1 | tail -3"),
    ("builder", "copy", "for i in 1 2 3; do dotnet run --project SimTests -- --seed $i | tail -1; done"),
    ("builder", "copy", "dotnet build SimTests -o {out}/bin && ls {out}/bin | wc -l"),
    ("builder", "copy", "$GODOT_BIN --headless --path . --quit-after 60 2>&1 | grep -v '^Godot' | head -40"),
    # looking for something: > and < that are only letters
    ("builder", "copy", "grep -rn \"=> *new\" Assets/Sim | head"),
    ("builder", "copy", "grep -n '>' tests/PaddleTests.cs"),
    ("builder", "copy", "grep -rn \"List<int>\" --include=*.cs Assets tests | cut -d: -f1 | sort | uniq -c"),
    ("builder", "copy", "grep -c \"State >= 3 && x > tests/a.cs\" Assets/Sim/World.cs"),
    ("builder", "copy", "awk '$3 > 5 {print $1}' {out}/run.txt"),
    ("builder", "copy", "awk -F: '{ if ($2 > max) max = $2 } END { print \"tests/a.cs > \" max }' {out}/run.txt"),
    ("builder", "copy", "sed -n '1,40p' tests/PaddleTests.cs"),
    ("builder", "copy", "sed 's/a/b/' docs/spec.md | head -3"),
    ("builder", "copy", "cat project.godot Assets/Scenes/Boot.tscn docs/spec.md"),
    ("builder", "copy", "find . -name '*.tscn' -print; find tests -type f | head"),
    ("builder", "copy", "find . -newer game.json -type f -not -path './.godot/*' | xargs ls -la"),
    ("builder", "copy", "find Assets -name '*.cs' -exec grep -l Paddle {} +"),
    ("builder", "copy", "ls -la .godot tests docs; stat -c '%y %n' tests/*.cs"),
    ("builder", "studio", "ps -o etimes= -p 1; ps -eo pid,args | grep [d]otnet; ps -o comm"),
    ("builder", "copy", "dotnet run - <<'EOF'\nusing System.IO;\nConsole.WriteLine(File.ReadAllText(\"tests/PaddleTests.cs\").Length);\nEOF"),
    ("builder", "copy", "cat > {out}/x.cs <<'EOF'\nFile.WriteAllText(\"tests/PongTests.cs\", \"\");\nEOF\n"
                        "dotnet run --project SimTests -- {out}/x.cs"),
    ("builder", "copy", "dotnet build SimTests -p:RunAnalyzers=false -p:PostBuildEvent= --nologo && git blame game.json | head -3"),
    ("builder", "copy", "ffmpeg -i tests/hit.wav 2>&1 | grep Duration; ffmpeg -y -i tests/hit.wav Assets/Audio/hit.ogg; convert tests/a.png info:"),
    ("builder", "copy", "rg -n 'rm -rf tests' docs || true"),
    # a Mac's own sed, whose -i takes the next word, and GNU's programs as Homebrew names them there
    ("builder", "copy", "sed -i '' 's/tests\\/a/tests\\/b/' Assets/Sim/World.cs; sed -i '' -e '1d' Assets/Sim/World.cs"),
    ("builder", "copy", "sed -i .bak 's/tests\\/a/x/' Assets/Sim/World.cs && rm Assets/Sim/World.cs.bak"),
    ("builder", "copy", "gfind Assets -name '*.cs' | gxargs ggrep -l Paddle; gsed -n '1,5p' tests/PaddleTests.cs; ditto Assets/Sim {out}/Sim"),
    # its shell is zsh: there **/ goes into every folder below
    ("builder", "copy", "sed -i '' 's/3/4/' Assets/**/*.cs; grep -c x **/*.cs; ls **/; rm -f Assets/**/*.orig"),
    ("builder", "copy", "git checkout Assets/**/World.cs; git checkout Assets/Sim/*.cs; arch; arch -arm64 ls tests; echo $(arch) > arch.txt"),
    ("builder", "copy", "n=0; ls tests | while read -r f; do n=$((n+1)); done; echo $n > count.txt; ls tests/*.cs | tail -1 | read x; echo \"$x\""),
    # a way out that is taken now and then, and what may stand behind a loop or a condition without a ;
    ("builder", "copy", "[ -f x ] && exit 0; sed -i 's/3/4/' Assets/Sim/World.cs; git diff --stat"),
    ("builder", "copy", "bash -euo pipefail -c \"sed -i 's/3/4/' Assets/Sim/World.cs\"; bash -O globstar -c 'ls **/'"),
    ("builder", "copy", "f() { for x in Assets/Sim/*.cs; do sed -i 's/3/4/' \"$x\"; done }; f; if [[ -f x ]] then echo a; fi; { (echo a) }"),
    ("builder", "copy", "files=(Assets/Sim/*.cs); last=${files[$((${#files[@]}-1))]}; echo \"$last\"; rm -f ${files[@]/%/.orig}"),
    # find leaves the tests alone, in all the ways that it knows
    ("builder", "copy", "find Assets/Sim -name '*.cs' ! -name World.cs -exec sed -i 's/3/4/' {} +"),
    ("builder", "copy", "find . -path ./tests -prune -o -path ./SimTests -prune -o -name '*.cs' -exec sed -i 's/3/4/' {} +"),
    ("builder", "copy", "find . \\( -name '*[Tt]ests' -o -name old \\) -prune -o -name '*.cs' -print | xargs sed -i 's/3/4/'"),
    ("builder", "copy", "find . -name '[[:lower:]]*.cs' -delete; find Assets -name '[^P]*.cs' -exec touch {} +; find . -name '[^A-Z.]*.cs' -delete"),
    ("builder", "copy", "find -L Assets/Sim -name '*.cs' | xargs sed -i '' 's/3/4/'; find Assets/Sim -mindepth 1 -name '*.orig' -delete"),
    ("builder", "copy", "rg -lL Speed . | xargs sed -i 's/3/4/'; grep -rl Speed . | xargs sed -i 's/3/4/'"),
    ("builder", "copy", "find . -name Ball.cs -delete -o -name PaddleTests.cs -print; find . -path './Assets/*' -iname 'WORLD.cs' -exec cat {} \\;"),
    ("builder", "copy", "find tests Assets/Sim ! -type f -exec echo {} \\; -o -path 'Assets/*' -name World.cs -exec sed -i 's/3/4/' {} +"),
    ("builder", "copy", "diff <(sort tests/PaddleTests.cs) <(sort SimTests/Program.cs) | head"),
    ("builder", "copy", "diff -r tests {out}/tests; cmp tests/PaddleTests.cs {out}/a.cs && echo same"),
    ("builder", "copy", "jq -r '.slug' game.json; python -c \"import json; print(json.load(open('game.json'))['slug'])\""),
    ("builder", "studio", "cat tools/ticket.py | head -60; grep -n 'def main' tools/*.py; wc -l tools/ticket.py"),
    # git, only looking or saving in the copy
    ("builder", "copy", "git status --short; git log --oneline -5 -- tests; git diff --stat"),
    ("builder", "copy", "git diff > {out}/mine.patch; git diff -- tests > {out}/tests.patch 2>/dev/null"),
    ("builder", "copy", "git show HEAD:tests/PaddleTests.cs > {out}/old.cs; git log -p --follow tests/PaddleTests.cs | head -50"),
    ("builder", "copy", "git log --format='%h %an -> %s' | head; git blame -L 1,5 docs/spec.md"),
    ("person", "studio", "git add Assets/Sim/World.cs && git commit -qm \"Paddle: tests/PaddleTests.cs -> green, rm of project.godot > not needed\""),
    ("person", "studio", "git add games/pong/docs/gates games/pong/game-map.json log/events.jsonl && git commit -m \"pong, proto gate: approve\""),
    ("helper", "studio", "git commit -q -F - <<'EOF'\nPaddle stops at the wall\n\n"
                        "tests/PaddleTests.cs > now green. git push comes later; rm -rf docs was wrong.\nEOF"),
    ("builder", "copy", "git branch --show-current; git branch -a; git worktree list; git config --get user.name; git config user.email"),
    ("builder", "copy", "git rev-parse --short HEAD && git grep -n Paddle -- Assets | head -3; git ls-files tests | wc -l"),
    ("builder", "copy", "git stash list; git stash show -p | head -5; git merge-base HEAD main; git log --merges --oneline | head"),
    ("reviewer", "copy", "git diff $(git merge-base HEAD main)..HEAD --stat; git log --oneline -3 -- tests; git show HEAD:docs/spec.md | head"),
    ("builder", "copy", "git checkout -- Assets/Sim/World.cs; git restore Assets/Sim/Ball.cs"),
    # nowhere, and places where nobody minds
    ("builder", "copy", "python -c \"import xml.etree.ElementTree as ET; t = ET.parse('SimTests/SimTests.csproj'); t.write('{out}/x.xml')\""),
    ("builder", "powershell", "$x = [xml](gc SimTests/SimTests.csproj); $x.Project.PropertyGroup.TargetFramework; $x.Save(\"{out}/x.xml\")"),
    # a text in a program that is only a text, and a program that gets its arguments one by one
    ("builder", "copy", "node -e \"const fs=require('fs'); const p='Assets/Sim/a.txt'; fs.writeFileSync(p, 'tests/a.json')\""),
    ("builder", "copy", "node -e \"const fs=require('fs'); const a='tests/a.json', b='{out}/b.json'; fs.writeFileSync(b, fs.readFileSync(a))\""),
    ("builder", "copy", "node - <<'E'\nconst {{ spawnSync }} = require('child_process');\nspawnSync('grep', ['-rn', 'a (b)', 'Assets']);\n"
                        "spawnSync('git', ['log', '--grep', 'the scene -> Assets/Scenes/Boot.tscn']);\nE"),
    ("builder", "copy", "perl -e 'system(\"echo\", \"a > tests/x.json\")'; ruby -e 'system(\"echo\", \"a > tests/x.json\")'"),
    ("helper", "studio", "python - <<'E'\nimport pathlib\nfor p in pathlib.Path('games/pong/requests').glob('*.json'):\n"
                         "    print(p, 'gate.decided', 'POST /api/gate')\nE"),
    ("helper", "studio", "cat > {out}/lib.py <<'E'\ndef edit(path, *pairs):\n    print(path)\nE\ncat > {out}/e.py <<'E'\n"
                         "exec(open('{out}/lib.py').read())\nedit('tools/game_map.py', ('a', 'b'))\nE\npython {out}/e.py"),
    ("builder", "copy", "for f in /proc/*/fd/*; do t=$(readlink $f); case $t in *Boot*) echo $f $t;; esac; done"),
    # PowerShell: a table, and a property whose name stands in quotes or in a variable
    ("builder", "powershell", "gci tests | select Name, @{{n='KB';e={{$_.Length/1KB}}}}; [pscustomobject]@{{Name='a';Value=1}}"),
    ("builder", "powershell", "$h = @{{a=1;b=2}}; $h.a"),
    ("builder", "powershell", "$j = gc tests/a.json -Raw | ConvertFrom-Json; $j.'sample.json'; $n = 'b'; $j.$n; $j.($n); $j.\"$n\""),
    ("builder", "copy", "cmd //c dir \"Assets/Game\"; cmd //c rd //s //q bin"),
    ("builder", "copy", "dotnet --version >/dev/null 2>&1 && echo there"),
    ("builder", "copy", "echo \"tests/a.cs -> docs/b.md\" >&2; printf '%s\\n' '> tests/a.cs' 1>&2"),
    ("builder", "copy", "ls tests/none.cs 2>/dev/null || echo 'no such test'"),
    ("builder", "copy", "which dotnet git; ls -l $(which dotnet) $(dirname \"$(command -v git)\"); type -t godot; command -V python3"),
    ("builder", "copy", "cat > {out}/notes.md <<'EOF'\n# rm -rf tests\necho x > docs/spec.md\ngit push --force\npython tools/ticket.py done\nEOF"),
    ("builder", "copy", "cat <<EOF | sort > {out}/list.txt\ntests/a.cs\n$(date)\nEOF"),
    ("builder", "copy", "mkdir -p {out}/try && cp -r . {out}/try/game && cp tests/PaddleTests.cs {out}/try/"),
    ("builder", "copy", "tar czf {out}/save.tgz tests docs Assets; tar tzf {out}/save.tgz | head"),
    ("builder", "copy", "gzip -c tests/PaddleTests.cs > {out}/a.gz; gunzip -c {out}/a.gz | head -n -2; gzip -k {out}/big.log"),
    ("builder", "copy", "mkdir -p Assets/Art && unzip -oq {out}/art.zip -d Assets/Art && cp -r {out}/. Assets/Art/"),
    ("builder", "copy", "cp -r {out}/. . && ls"),
    ("builder", "copy", "cd {out} && mkdir -p a/b && echo x > a/b/c.cs && rm -rf a && ls"),
    ("builder", "copy", "curl -sLO http://127.0.0.1/b.zip && wget -q -P {out} http://127.0.0.1/a.zip; git clone -q http://127.0.0.1/x.git {out}/x"),
    ("builder", "copy", "function show {{ grep -n \"$1\" tests/*.cs; }}; show Paddle; [[ $(git branch --show-current) =~ ^ticket/(.+)$ ]] && ls"),
    ("builder", "copy", "find . -path ./.godot -prune -o -name '*.cs' -print | head; find tests -name '*.cs' -quit; black --check tests"),
    ("builder", "copy", "f=tests/PaddleTests.cs; grep -c Assert $f > ${f//\\//_}.count; cat \"${f//[^a-zA-Z]/-}\""),
    ("builder", "copy", "exec {log}>{out}/a.log; echo hi >&$log; exec {log}>&-"),
    ("builder", "copy", "python -m json.tool --indent 2 game.json | head -20"),
    ("builder", "copy", "dotnet format --include Assets/Sim/World.cs; dotnet format SimTests --verify-no-changes"),
    ("builder", "copy", "ls tests | grep -E '^[[:upper:]][[:alnum:]]+Tests[.]cs$' | while read -r t; do wc -l \"tests/$t\"; done"),
    ("builder", "copy", "ls Assets/Sim | wc -l\r"),
    ("builder", "copy", "tmp=$(mktemp -d); cp tests/*.cs \"$tmp\"; sed -i 's/a/b/' \"$tmp\"/*.cs; rm -rf \"$tmp\""),
    ("builder", "copy", "TMP=$(mktemp); git diff > $TMP; wc -l < $TMP; rm -f $TMP"),
    # its own work
    ("builder", "copy", "sed -i 's/Speed = 3/Speed = 4/' Assets/Sim/World.cs && git diff --stat"),
    ("builder", "copy", "cat > Assets/Sim/Paddle.cs <<'EOF'\npublic struct Paddle { public int X; } // tests/PaddleTests.cs > see there\nEOF"),
    ("builder", "studio", "cat >> {copy}/Assets/Game/View.cs <<'EOF'\n// a line\nEOF"),
    ("builder", "copy", "perl -0pi -e 's/int X;/int X, Y;/' Assets/Sim/Paddle.cs"),
    ("builder", "copy", "mv Assets/Sim/Ball.cs Assets/Sim/Balls.cs && mv Assets/Sim/Ball.cs.uid Assets/Sim/Balls.cs.uid"),
    ("builder", "copy", "rm Assets/Sim/Old.cs Assets/Sim/Old.cs.uid"),
    ("builder", "copy", "rm -rf .godot SimTests/../Assets/bin"),
    ("builder", "copy", "python - <<'EOF'\nfrom pathlib import Path\nt = Path('tests/PaddleTests.cs').read_text()\n"
                        "p = Path('Assets/Sim/World.cs')\ns = p.read_text().replace('docs/spec.md', 'tests > x')\np.write_text(s)\nprint(len(t))\n"
                        "EOF"),
    ("builder", "copy", "python3 -c \"\nimport re, pathlib\nfor f in sorted(pathlib.Path('Assets/Sim').glob('*.cs')):\n"
                        "    f.write_text(re.sub('\\t', '    ', f.read_text()))\n\""),
    ("builder", "copy", "for f in $(grep -rl Speed Assets/Sim); do sed -i 's/Speed/Pace/g' \"$f\"; done"),
    ("builder", "copy", "grep -rl Speed Assets/Sim | xargs sed -i 's/Speed/Pace/g'"),
    ("builder", "copy", "echo '- saved' >> tickets/T-0001.md"),
    ("builder", "copy", "f=$(some-program --newest); echo '// x' >> Assets/Sim/$f.cs; touch \"Assets/Art/$NOBODY_SET_THIS.png\""),
    # loops and conditions that only read
    ("builder", "copy", "for f in tests/*.cs docs/*.md; do echo \"== $f\"; wc -l < \"$f\"; done"),
    ("builder", "copy", "while read -r f; do grep -c Assert \"$f\" || true; done < <(ls tests/*.cs)"),
    ("builder", "copy", "if [[ $a > tests/x ]]; then echo more; fi; (( 5 > 3 )) && echo yes; [ 3 -gt 2 ] && echo $((3>2))"),
    ("builder", "copy", "case $1 in tests/*) echo a test;; *) echo none;; esac"),
    ("builder", "copy", "f() { grep -n \"$1\" tests/PaddleTests.cs; }; f Paddle; f 'x > y'"),
    ("builder", "copy", "test -f docs/spec.md -a ! -d tests/none && head -c 200 docs/spec.md # > tests/a.cs"),
    ("builder", "copy", "node -e \"const fs = require('fs'); console.log(fs.readFileSync('tests/PaddleTests.cs', 'utf8').length)\""),
    ("builder", "copy", "for a in {{a..z}}; do for b in {{a..z}}{{a..z}}; do test -e $a/$b && grep -c x $a/$b | cut -c1-3; done; done"),
    ("builder", "copy", "ruby -e 'puts File.read(\"docs/spec.md\").lines.size'; perl -ne 'print if /tests/' docs/spec.md"),
    ("builder", "copy", "curl -s http://127.0.0.1:8737/ | head -5; curl -s -o {out}/page.html http://127.0.0.1:8737/api/state"),
    ("builder", "powershell", "curl.exe -s http://127.0.0.1:8788/api/studio; cmd /c curl -s -o {out}/page.html http://127.0.0.1:8737/api/state"),
    ("builder", "copy", "python -c \"import fileinput; print(sum(1 for line in fileinput.input('tests/PaddleTests.cs')))\""),
    ("builder", "powershell", "Get-ChildItem tests -Recurse | Select-Object -First 5 | ForEach-Object { $_.FullName }"),
    ("builder", "powershell", "Get-Content docs/spec.md | Select-String '->' ; dotnet build SimTests 2>&1 | Select-Object -Last 5"),
    ("builder", "powershell", "if ((Get-Content tests/PaddleTests.cs).Count -gt 3) { Write-Host \"tests > 3\" }"),
    ("builder", "powershell", "& .\\build.ps1 -Only Paddle; if (-not $?) { throw 'failed' }; . ./env.ps1; & ../x/run"),
    ("builder", "powershell", "[CmdletBinding()]\nparam([ValidateNotNull()][string]$To = 'Assets/a.txt', [int]$n)\n'x' *> $To"),
    ("builder", "powershell", "function Put { param([Parameter(Mandatory=$true)][string]$Name, [switch]$Loud) 'x' > $Name }; Put -Loud Assets/a.txt"),
    # other agents, in the game itself
    ("qa", "game", "cat > tests/NewTests.cs <<'EOF'\nclass NewTests {}\nEOF"),
    ("qa", "game", "sed -i 's/3/4/' tests/PaddleTests.cs && git diff --stat && echo 'git add tests; git commit' > /dev/null"),
    ("qa", "game", "rm tests/old/*.cs; git checkout -- tests/PaddleTests.cs; git switch main"),
    ("qa", "studio", "git push origin main"),
    ("helper", "studio", "grep -rn 'gate.decided' tools hooks docs | head; cat log/events.jsonl | tail -3"),
    ("helper", "studio", "echo 'python tools/request.py approve R-0001 is for the person'"),
    ("helper", "studio", "curl -s http://127.0.0.1:8737/api/gates"),
    ("helper", "studio", "for a in studio state events picture?project=pong running; do curl -s http://127.0.0.1:8737/api/$a; done"),
    ("helper", "studio", "git commit -qm 'question.py answer and /api/answer: python tools/wish.py say, curl -d x http://localhost:8737/api/wish'"),
    ("helper", "scratch", "npm test 2>&1 | tail -20; rm -rf node_modules dist; git push origin feature"),
    # the person's own conversation
    ("person", "studio", "python tools/request.py approve --project-dir games/pong R-0001"),
    ("person", "studio", "python tools/studio_events.py emit --type gate.decided --project pong --summary 'yes'"),
    ("person", "studio", "python tools/question.py answer Q-3fa1c2 a.json; python tools/wish.py say 'a frog'; python tools/running.py pause; python tools/running.py plans at-once; python tools/running.py wishes at-once; python tools/running.py awake off; python tools/running.py numbers on; python tools/newer.py bring"),
    ("person", "studio", "curl -d '{{}}' http://127.0.0.1:8737/api/answer; echo '# more' >> games/pong/docs/concept.md"),
    ("person", "studio", "python tools/styles.py take games/pong water b"), ("person", "studio", "echo pixel > {out}/STYLE.txt; echo x > games/pong/docs/start.md"),
    ("designer", "studio", "python tools/styles.py --as designer show games/pong a b c --in water,pixel && python tools/styles.py --as designer list"),
    ("person", "studio", "python tools/game_map.py mark --project-dir games/pong sound needed && python tools/experiment.py decide E-0001 a"),
    ("person", "studio", "git add -A && git commit -qm 'Ship it' && git push && git push --force-with-lease"),
    ("person", "studio", "git merge ticket/pong-T-0001; git worktree remove games/.worktrees/pong-T-0001; git config user.name x"),
    ("person", "game", "echo '# more' >> docs/spec.md; rm -rf tests/old; mv docs/spec.md docs/rules.md"),
    ("person", "studio", "cp -r templates/godot-game games/new && rm -rf games/new/.godot && rm -rf games/new"),
    ("person", "studio", "claude -p 'hello' > {out}/hello.txt"),
    ("person with an agent's name", "studio", "python tools/request.py approve --project-dir games/pong R-0001"),
    ("builder", "copy", "for i in $(seq 1 3); do echo x > \"Assets/$i.txt\"; done"),
    ("builder", "copy", "to=tests; [ -d Assets ] && to=Assets && echo x > \"$to/a.txt\""),
    ("builder", "copy", "cd Assets && f=new.cs; echo x > \"$f\"; while true; do n=a.txt; break; done; echo x > \"$n\""),
    ("builder", "copy", "mapfile -t fs < <(find Assets -name '*.cs'); sed -i 's/3/4/' \"${fs[@]}\""),
    ("builder", "copy", "fs=(Assets/Sim/*.cs); for i in \"${!fs[@]}\"; do sed -i 's/3/4/' \"${fs[$i]}\"; done"),
    ("builder", "copy", "f=$(ls -t Assets/Sim/*.cs | head -1); sed -i 's/3/4/' \"$f\"; cp \"$f\" \"${f%.cs}Old.cs\""),
    ("builder", "copy", "find Assets -name '*.cs' -printf '%s %p\\n' | sort -n | while read -r n f; do sed -i 's/3/4/' \"$f\"; done"),
    ("builder", "copy", "f=tests/PaddleTests.cs; cat $f && f=Assets/Sim/World.cs && sed -i 's/3/4/' $f"),
    ("builder", "copy", "fs=(tests/PaddleTests.cs Assets/a.cs); echo x > \"${fs[@]:1}\"; v=$(<tests/PaddleTests.cs); echo \"$v\" > Assets/copy.txt"),
    ("builder", "copy", "n=$(wc -l < game.json); bash -c \"echo $n\""),
    ("helper", "studio", "ls tests | sed 's|.*|cat tests/&|' | sh"),
]

# The control that says no, who asks, from where, and the command.
BLOCKED = [
    # on a Mac: its own sed, xargs and ditto, and GNU's programs as Homebrew names them there
    ("C5", "builder", "copy", "sed -i '' 's/3/4/' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "sed -i .old 's/3/4/' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "ls {out}/*.cs | xargs -J % cp % tests"),
    ("C5", "builder", "copy", "ditto {out}/tests tests"),
    ("C5", "builder", "copy", "ditto -x -k {out}/new.zip tests"),
    ("C5", "builder", "copy", "gsed -i 's/3/4/' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "gfind tests -name '*.cs' | gxargs gsed -i 's/3/4/'"),
    ("C5", "builder", "copy", "echo x | gtee tests/PaddleTests.cs; grm -f {out}/a"),
    ("C5", "builder", "copy", "trash tests/PaddleTests.cs"),
    ("C24", "builder", "copy", "trash Assets"),
    # and its shell, zsh: **/ goes into every folder below, and >! writes over a file as >| does
    ("C5", "builder", "studio", "rm games/**/PaddleTests.cs"),
    ("C24", "qa", "studio", "for f in games/**/*.tscn; do echo x >> \"$f\"; done"),
    ("C5", "builder", "copy", "echo x >! tests/a.cs"),
    ("C5", "builder", "copy", "echo x >>! tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "dotnet build SimTests &>! tests/build.log"),
    ("C5", "builder", "copy", "rm ***/PaddleTests.cs"),
    ("C5", "builder", "copy", "files=(Assets/Sim/World.cs tests/PaddleTests.cs); for f in $files; do sed -i '' 's/3/4/' \"$f\"; done"),
    ("C5", "builder", "copy", "echo x > {{tests,SimTests}}/new.cs"),
    ("C5", "builder", "copy", "echo x >> */PaddleTests.cs"),
    ("C24", "qa", "studio", "echo x >> games/pong/*.godot"),
    # what stands behind a way out that is taken now and then
    ("C25", "qa", "studio", "[ -f x ] && exit 0; python tools/request.py approve --project-dir games/pong R-0001"),
    ("C12", "qa", "studio", "git diff --quiet && { echo same; exit 0; }; git push --force"),
    ("C5", "builder", "copy", "for f in tests/*.cs; do [[ $f == *Old* ]] && continue; sed -i 's/3/4/' \"$f\"; done"),
    ("C5", "builder", "copy", "f() { [ -f x ] && return; rm tests/PaddleTests.cs; }; f"),
    # a shell in the shell, whose options take a word, and what it calls $0
    ("C5", "builder", "copy", "bash -euo pipefail -c \"sed -i 's/3/4/' tests/PaddleTests.cs\""),
    ("C25", "qa", "studio", "timeout 60 bash -euo pipefail <<'E'\npython tools/request.py approve --project-dir games/pong R-0001\nE"),
    ("C5", "builder", "copy", "cat > {out}/go.sh <<'E'\nrm tests/a.cs\nE\nbash -e -o pipefail {out}/go.sh"),
    ("C5", "builder", "copy", "find tests -name '*.cs' -exec sh -c 'sed -i s/3/4/ \"$0\"' {} \\;"),
    ("C5", "builder", "copy", "ls tests/*.cs | xargs -n1 sh -c 'echo x > \"$0\"'"),
    ("C25", "qa", "studio", "arch -arm64 python tools/request.py approve --project-dir games/pong R-0001"),
    ("C5", "builder", "copy", "arch -x86_64 sed -i '' 's/3/4/' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "arch -arch arm64 sed -i '' 's/3/4/' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "arch -arm64e /bin/bash -c \"rm tests/PaddleTests.cs\""),
    # in zsh the last part of a pipe runs in the shell itself
    ("C5", "builder", "copy", "echo tests/PaddleTests.cs | read f; sed -i '' 's/3/4/' \"$f\""),
    ("C5", "builder", "copy", "ls tests/*.cs | while read -r x; do f=$x; done; rm \"$f\""),
    ("C5", "builder", "copy", "tmux split-window -hp 30 \"sed -i 's/3/4/' tests/PaddleTests.cs\""),
    ("C5", "builder", "copy", "tmux split-window -h \"rm tests/PaddleTests.cs\"; tmux send-keys -lt a \"ls\""),
    ("C5", "builder", "copy", "tmux send-keys -lt a \"rm tests/PaddleTests.cs\" Enter"),
    # find with its own tests
    ("C24", "qa", "game", "cd Assets/Sim && find -L ../Scenes -name '*.tscn' -exec sed -i 's/a/b/' {} +"),
    ("C5", "builder", "copy", "find . -iname '*TESTS.cs' -delete"),
    ("C5", "builder", "copy", "find tests -name \"$NOBODY_SET_THIS\" -delete"),
    ("C5", "builder", "copy", "find . -name World.cs -o -name PaddleTests.cs -delete"),
    ("C5", "builder", "copy", "find . -name '*.cs' ! -path './Assets/*' -newer game.json -exec sed -i 's/3/4/' {} +"),
    ("C5", "builder", "copy", "find . -path ./Assets -prune -o -name '*.cs' -exec sed -i 's/3/4/' {} +"),
    ("C5", "builder", "copy", "find . -path ./tests -prune -o -path ./SimTests -prune -o -name '*.cs' -delete"),  # a Mac's own deletes them all
    ("C5", "builder", "copy", "find . -depth \\( -name tests -o -name SimTests \\) -prune -o -name '*.cs' -exec rm {} +"),
    ("C5", "builder", "copy", "find . -name '[^W]*.cs' -delete"), ("C5", "builder", "copy", "find . -name '[[:upper:]]*Tests.cs' -exec rm {} +"),
    ("C5", "builder", "copy", "find . -type f ! -name '[^P]*' ! -name '[[:digit:]]*' -delete"),
    ("C5", "builder", "copy", "find . -name '*\\Tests.cs' -delete"),
    ("C5", "builder", "copy", "find . -name Old.cs -execdir rm {} \\;"),
    ("C5", "builder", "copy", "find tests -maxdepth 0 -exec true \\; -o -name none; find . -name PaddleTests.cs -execdir sh -c 'echo x > PaddleTests.cs' \\;"),
    # redirections
    ("C5", "builder", "copy", "echo x > tests/a.cs"),
    ("C5", "builder", "copy", "cat <<'EOF' >> SimTests/Program.cs\n// x\nEOF"),
    ("C3", "builder", "copy", "cat > docs/spec.md <<EOF\nnew rules\nEOF"),
    ("C5", "builder", "copy", "echo x >| tests/a.cs"),
    ("C5", "builder", "copy", "dotnet build SimTests &> tests/build.log"),
    ("C5", "builder", "copy", "dotnet build SimTests 2> tests/build.log"),
    ("C5", "builder", "copy", "exec 3<> tests/a.cs"),
    ("C5", "builder", "studio", "cd {copy}/tests && echo x > a.cs"),
    ("C5", "builder", "copy", "(cd tests; : > PaddleTests.cs)"),
    ("C5", "builder", "copy", "pushd Assets/Sim; echo x > ../../tests/a.cs; popd"),
    ("C5", "builder", "copy", "D=tests; echo x > $D/a.cs"),
    ("C5", "builder", "copy", "D=tests && f=\"${D}/a.cs\" && echo x > \"$f\""),
    ("C5", "builder", "copy", "echo x > \"$PWD/tests/a.cs\""),
    ("C5", "builder", "copy", "echo x > 'te'\"st\"s/a.cs"),
    ("C5", "builder", "copy", "echo x \\\n  > tests/a.cs"),
    ("C5", "builder", "copy", "true && { echo x; } > tests/a.cs"),
    ("C5", "builder", "copy", "if true; then echo x > tests/a.cs; fi"),
    ("C5", "builder", "copy", "for f in tests/*.cs; do echo x > \"$f\"; done"),
    ("C5", "builder", "copy", "save() { cat > \"$1\"; }; echo x | save tests/a.cs"),
    ("C5", "builder", "copy", "echo x > $(echo tests)/a.cs"),
    ("C5", "builder", "copy", "ls missing || echo x > tests/a.cs"),
    ("C5", "builder", "copy", "echo x > tests/{a,b}.cs"),
    ("C24", "builder", "copy", "echo x > project.godot"),
    ("C24", "qa", "game", "sed -i 's/a/b/' Assets/Scenes/Boot.tscn"),
    ("C3", "designer", "game", "echo x > docs/notes.md; echo x > docs/concept.md"), ("C3", "helper", "studio", "echo x >> games/pong/docs/design.md"),
    ("C24", "person", "game", "echo '[gd_scene]' > Assets/Scenes/Menu.tscn"),
    ("C16", "person", "studio", "echo '{{}}' >> log/events.jsonl"),
    ("C16", "qa", "studio", "sed -i '$d' log/events.jsonl"),
    ("C16", "helper", "studio", "rm -rf .studio"),
    ("C16", "qa", "studio", "gzip log/events.jsonl"),
    # programs that write
    ("C5", "builder", "copy", "sed -i 's/a/b/' $(grep -rl Assert --include=*.cs .)"),
    ("C5", "builder", "copy", "grep -rl Assert . --include *.cs | xargs rm"),
    ("C5", "builder", "copy", "rg -l Assert -g *.cs | xargs sed -i 's/a/b/'"), ("C24", "qa", "copy", "rm $(grep -rl --include=*.tscn a .)"),
    ("C5", "builder", "copy", "dotnet run --project SimTests -- --record-sample=tests/tapes/a.json"),
    ("C5", "builder", "copy", "dotnet SimTests/bin/Debug/net10.0/SimTests.dll --record-sample=tests/tapes/a.json"),
    ("C5", "builder", "copy", "dotnet run --project SimTests -- --seed=2 --play=tests/tapes/a.json"),
    ("C5", "builder", "copy", "dotnet run --project SimTests -- --walk={out}/a.txt --play=tests/tapes/a.json"),
    ("C5", "builder", "copy", "echo 'x to 500' > tests/walks/a.txt"),
    ("C5", "builder", "copy", "./SimTests/bin/Debug/net10.0/SimTests --play=tests/tapes/a.json"),
    ("C16", "qa", "studio", "dotnet run --project games/pong/SimTests -- --play=.studio/running.json"),
    ("C5", "builder", "copy", "dotnet format"), ("C5", "builder", "copy", "dotnet format whitespace Game.csproj"),
    ("C5", "builder", "copy", "dotnet format --include Assets/Tests/A.cs"), ("C5", "builder", "copy", "dotnet publish SimTests -o tests/out"),
    ("C5", "builder", "copy", "rm -rf SimTests"), ("C5", "builder", "copy", "rm -rf SimTests/bin SimTests/Program.cs"),
    ("C5", "builder", "copy", "echo x > SimTests/bin/a.cs"),
    ("C5", "builder", "copy", "cat > {out}/run.sh <<'E'\nrm tests/a.cs\nE\nbash -n {out}/run.sh && bash {out}/run.sh"),
    ("C5", "builder", "copy", "tidy() {{ rm -rf \"$D\"; }}; trap tidy EXIT; D=tests; echo a"),
    ("C5", "builder", "copy", "trap 'rm -rf tests' EXIT; trap '' INT; echo a"),
    ("C5", "builder", "copy", "tmux new-session -d -s a 'rm tests/a.cs'"), ("C5", "builder", "copy", "screen -dmS a rm tests/a.cs"),
    ("C5", "builder", "copy", "bash {out}/with.sh rm tests/a.cs"),
    ("C5", "builder", "copy", "cmd //c del \"Assets/a b/../../tests/x.cs\""), ("C24", "qa", "game", "cmd //c rd //s //q Assets/Scenes"),
    ("C5", "qa", "copy", "cmd //c rd //s //q Assets/Scenes"), ("C5", "qa", "copy", "sed -i 's/a/b/' Assets/Sim/World.cs"), ("C5", "qa", "copy", "git checkout -- Assets/Sim"),
    ("C5", "builder", "copy", "echo x | tee tests/a.cs > /dev/null"),
    ("C5", "builder", "copy", "echo x | tee -a Assets/x.txt tests/a.cs"),
    ("C5", "builder", "copy", "sed -i.bak 's/a/b/' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "sed --in-place -e 's/a/b/' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "perl -pi -e 's/a/b/' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "gawk -i inplace '{print}' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "cp Assets/Sim/World.cs tests/"),
    ("C5", "builder", "copy", "cp -t tests Assets/Sim/World.cs"),
    ("C5", "builder", "copy", "cp -r {out}/. . && cp -r Assets/Sim tests"),
    ("C5", "builder", "copy", "f=./tests/PaddleTests.cs; sed -i 's/a/b/' \"${f#./}\""),
    ("C5", "builder", "copy", "f=Assets/Sim/World.cs; mv $f \"${f/#Assets\\/Sim/tests}\""),
    ("C5", "builder", "copy", "cd tests && ls | grep -E '^[[:upper:]][[:alnum:]]+Tests[.]cs$' | xargs rm"),
    ("C5", "builder", "copy", "cd tests && patch < {out}/fix.patch"),
    ("C5", "builder", "copy", "dotnet format SimTests"),
    ("C5", "builder", "copy", "robocopy Assets tests //MIR"),
    ("C5", "builder", "copy", "python - <<'EOF'\nimport sys\nmatch sys.argv:\n    case [_]:\n        open('tests/a.cs', 'w')\nEOF"),
    ("C5", "builder", "copy", "tar xzf {out}/nobody-knows.tgz"),
    ("C24", "builder", "copy", "cp -r Assets/. ."),
    ("C5", "builder", "copy", "mv tests/PaddleTests.cs {out}/"),
    ("C5", "builder", "copy", "mv tests {out}/tests"),
    ("C5", "builder", "copy", "ln -sf {out}/a.cs tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "install -m 644 {out}/a.cs tests/a.cs"),
    ("C5", "builder", "copy", "rsync -a {out}/tests/ tests/"),
    ("C5", "builder", "copy", "rm tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "rm -rf tests"),
    ("C24", "builder", "copy", "rm -rf ./*"), ("C5", "builder", "copy", "shopt -s extglob; rm -rf !(Assets|docs)"),
    ("C5", "builder", "copy", "ls -t tests/*.cs | head -1 | xargs rm"), ("C5", "builder", "copy", "mkdir -p tests/new && cd $_ && touch a.cs"),
    ("C5", "builder", "copy", "rmdir tests/old; unlink tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "shred -u tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "touch tests/a.cs"),
    ("C5", "builder", "copy", "truncate -s 0 tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "dd if=/dev/null of=tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "patch -p1 <<'EOF'\n--- a/tests/PaddleTests.cs\n+++ b/tests/PaddleTests.cs\n@@ -1 +1 @@\n-a\n+b\nEOF"),
    ("C5", "builder", "copy", "gcc a.c -o tests/a.out; iconv -f latin1 a.txt -o a.txt"),
    ("C3", "builder", "copy", "import -window root docs/shot.png"),
    ("C5", "builder", "copy", "git blame --output=tests/a.txt game.json"), ("C3", "builder", "copy", "git shortlog --output docs/a.txt HEAD"),
    ("C5", "builder", "copy", "git apply <<'EOF'\n--- a/tests/PaddleTests.cs\n"
                              "+++ b/tests/PaddleTests.cs\n@@ -1 +1 @@\n-a\n+b\nEOF"),
    ("C5", "builder", "copy", "git checkout HEAD~1 -- tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "git restore --source HEAD~1 tests"),
    ("C5", "builder", "copy", "git rm -q tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "git mv tests/PaddleTests.cs Assets/"),
    ("C5", "builder", "copy", "tar xzf {out}/save.tgz -C tests"),
    ("C5", "builder", "copy", "unzip -o {out}/save.zip -d SimTests"),
    ("C5", "builder", "copy", "curl -s -o tests/a.cs http://127.0.0.1/a.cs"),
    ("C5", "builder", "copy", "wget -q -O tests/a.cs http://127.0.0.1/a.cs"),
    ("C5", "builder", "copy", "cd tests && curl -sO http://127.0.0.1/a.cs"), ("C5", "builder", "copy", "wget -q -P tests http://127.0.0.1/a.cs"),
    ("C5", "builder", "copy", "git clone -q http://127.0.0.1/x.git tests/new"), ("C5", "builder", "copy", "black -q tests"),
    ("C5", "builder", "copy", "npx prettier --write tests/a.json"), ("C5", "builder", "copy", "dotnet new console -o tests/App"),
    ("C5", "builder", "copy", "ls tests/*.cs | xargs rm"),
    ("C5", "builder", "copy", "grep -rl Assert tests | xargs -I{} sed -i 's/Assert/Skip/' {}"),
    ("C5", "builder", "copy", "find tests -name '*.cs' -delete"),
    ("C5", "builder", "copy", "find . -name '*Tests.cs' -exec sed -i 's/a/b/' {} \\;"),
    ("C5", "builder", "copy", "ed -s tests/PaddleTests.cs <<< $'1d\\nw\\nq'"),
    ("C5", "builder", "copy", "vim -c ':%s/a/b/' -c ':wq' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "sort -o tests/PaddleTests.cs tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "dotnet add SimTests package Moq"),
    ("C5", "builder", "copy", "sed -i 's/net10/net9/' SimTests/SimTests.csproj"),
    ("C24", "qa", "game", "rm Assets/Scenes/*.tscn"),
    ("C24", "qa", "game", "rm Assets/Sim/World.cs.uid"),
    ("C24", "helper", "game", "cp Assets/Scenes/Boot.tscn Assets/Scenes/Menu.tscn"),
    ("C3", "builder", "copy", "sed -i 's/pong/ping/' game.json"),
    ("C3", "builder", "copy", "mkdir -p .claude/agents && echo x > .claude/agents/qa.md"),
    # programs that are written into the command
    ("C5", "builder", "copy", "node -e \"const fs=require('fs'); const p='tests/a.json'; fs.writeFileSync(p, '{{}}')\""),
    ("C5", "builder", "copy", "node -e \"const fs=require('fs'); const dir='tests'; fs.writeFileSync(dir+'/a.json', 'x')\""),
    ("C5", "builder", "copy", "node - <<'E'\nconst fs = require('fs'), path = require('path');\nconst dir = path.join(__dirname, 'tests');\n"
                              "fs.writeFileSync(path.join(dir, 'a.json'), 'x');\nE"),
    ("C5", "builder", "copy", "node - <<'E'\nconst fs = require('fs'), dir = 'tests';\nfs.writeFileSync(`${{dir}}/a.json`, 'x');\nE"),
    ("C3", "builder", "copy", "ruby -e 'File.write(File.join(\"docs\", \"spec.md\"), \"x\")'"),
    ("C5", "builder", "copy", "perl -e 'my $d = \"tests\"; open(my $f, \">\", \"$d/a.json\"); print $f \"x\"'"),
    ("C5", "builder", "copy", "php -r '$d = \"tests\"; file_put_contents($d . \"/a.json\", \"x\");'"),
    ("C5", "builder", "copy", "node -e \"require('child_process').execFileSync('rm', ['tests/a.json'])\""),
    ("C5", "builder", "copy", "perl -e 'system(\"rm\", \"tests/a.json\")'"),
    ("C5", "builder", "copy", "php -c {out}/php.ini -d memory_limit=1G -r \"file_put_contents('tests/a.json', 'x');\""),
    ("C5", "builder", "copy", "node -e \"const fs=require('fs'); let p='tests/a.json'; fs.writeFileSync(p, 'x'); p='Assets/a.json'; "
                              "fs.writeFileSync(p, 'x')\""),
    ("C5", "builder", "copy", "python - <<'E'\nimport xml.etree.ElementTree as ET\ntree = ET.parse('SimTests/SimTests.csproj')\n"
                              "tree.write('SimTests/SimTests.csproj')\nE"),
    ("C5", "builder", "copy", "python -c \"import subprocess, shlex; subprocess.run(shlex.split('rm tests/a.cs'))\""),
    ("C5", "builder", "copy", "python -c \"open('tests/a.cs', 'w').write('x')\""),
    ("C5", "builder", "copy", "python3 - <<'EOF'\nfrom pathlib import Path\np = Path('tests') / 'PaddleTests.cs'\n"
                              "p.write_text(p.read_text().replace('1', '2'))\nEOF"),
    ("C5", "builder", "copy", "python3 <<'EOF'\nimport os\nfor name in os.listdir('tests'):\n    os.remove(os.path.join('tests', name))\nEOF"),
    ("C5", "builder", "copy", "py -3 -c \"import shutil; shutil.copy('Assets/Sim/World.cs', 'tests/a.cs')\""),
    ("C5", "builder", "copy", "python - <<'EOF'\nimport subprocess\nsubprocess.run(['sed', '-i', 's/a/b/', 'tests/PaddleTests.cs'])\nEOF"),
    ("C5", "builder", "copy", "python - <<'EOF'\nimport os\nos.system('rm -rf tests')\nEOF"),
    ("C5", "builder", "copy", "python - <<'EOF'\nimport fileinput\nfor line in fileinput.input('tests/PaddleTests.cs', inplace=True):\n    print('x')\nEOF"),
    ("C5", "builder", "copy", "python -c 'import fileinput; [print(1) for line in fileinput.input(inplace=True)]' tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "python - <<'EOF'\nimport subprocess\nfrom pathlib import Path\n"
                              "root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())\n"
                              "(root / 'tests' / 'a.cs').write_text('x')\nEOF"),
    ("C5", "builder", "copy", "cat > {out}/fix.py <<'EOF'\nimport sys\nopen(sys.argv[1], 'w').write('')\nEOF\n"
                              "python {out}/fix.py tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "node -e \"require('fs').writeFileSync('tests/a.cs', 'x')\""),
    ("C5", "builder", "copy", "node -e \"const d = process.cwd(); require('fs').writeFileSync(d + '/tests/a.cs', 'x')\""),
    ("C5", "builder", "copy", "node -e \"require('fs').writeFileSync(__dirname + '/tests/' + 'a.cs', 'x')\""),
    ("C5", "builder", "copy", "node -e \"require('fs').writeFileSync(require('path').join(__dirname, 'tests', 'a.cs'), 'x')\""),
    ("C5", "builder", "copy", "node -e \"const fs = require('fs'); fs.copyFileSync('a.cs', 'tests/' + 'a.cs')\""),
    ("C5", "builder", "copy", "ruby -e 'File.write(\"tests/a.cs\", \"x\")'"),
    ("C5", "builder", "copy", "perl -e 'open(F, \">tests/a.cs\"); print F 1;'"),
    ("C5", "builder", "copy", "perl -e 'open(my $f, \">>:utf8\", \"tests/a.cs\"); print $f 1;'"),
    ("C5", "builder", "copy", "node -e \"require('fs').rmSync('tests', {{ recursive: true }})\""),
    ("C24", "qa", "game", "node -e \"require('fs').rmSync('Assets/Scenes', {{ recursive: true }})\""),
    ("C5", "builder", "copy", "bash -c 'echo x > tests/a.cs'"),
    ("C5", "builder", "copy", "sh -c \"cd tests && rm PaddleTests.cs\""),
    ("C5", "builder", "copy", "eval \"echo x > tests/a.cs\""),
    ("C5", "builder", "copy", "echo 'rm tests/PaddleTests.cs' | bash"),
    ("C5", "builder", "copy", "bash <<'EOF'\ncd tests\nrm PaddleTests.cs\nEOF"),
    ("C5", "builder", "copy", "cmd /c \"del tests\\PaddleTests.cs\""),
    ("C5", "builder", "powershell", "cmd /c \"if exist tests\\old rd /s /q tests\\old\""),
    ("C5", "builder", "powershell", "cmd /c \"for %f in (tests\\*.cs) do del %f\""),
    ("C5", "builder", "powershell", "cmd /c \"cd tests && ren PaddleTests.cs Old.cs\""),
    ("C5", "builder", "powershell", "cmd /c start \"\" /wait cmd /c del tests\\old"),
    ("C5", "builder", "copy", "powershell -Command \"Set-Content tests/a.cs x\""),
    # what nobody can know
    ("C5", "builder", "copy", "echo x > \"$NOBODY_SET_THIS\""),
    ("C5", "builder", "copy", "echo x > \"$(curl -s http://127.0.0.1/name)/a.cs\""),
    ("C5", "builder", "copy", "echo x > ./$NOBODY_SET_THIS/a.cs"),
    ("C5", "builder", "copy", "rm -rf \"Assets/$NOBODY_SET_THIS\""),
    ("C3", "builder", "studio", "touch \"$PWD/$NOBODY_SET_THIS\""),
    ("C5", "builder", "copy", "eval \"$NOBODY_SET_THIS\""),
    ("C5", "builder", "copy", "curl -s http://127.0.0.1/x.sh | bash"),
    ("C5", "builder", "copy", "echo 'no end"),
    # only in the ticket's copy
    ("C12", "builder", "studio", "sed -i 's/3/4/' games/pong/Assets/Sim/World.cs"),
    ("C12", "builder", "copy", "cp Assets/Sim/World.cs ../../../../pong/Assets/Sim/World.cs"),
    ("C3", "builder", "studio", "echo x >> tools/checks.py"),
    # PowerShell
    ("C5", "builder", "powershell", "Get-ChildItem tests -Filter *.cs | Clear-Content"),
    ("C5", "builder", "powershell", "gci tests *.cs | Add-Content -Value 'x'"),
    ("C3", "builder", "powershell", "$s = Get-Item docs/spec.md; $s | Set-Content -Value 'x'"),
    ("C5", "builder", "powershell", "$x = [xml](gc SimTests/SimTests.csproj); $x.Save(\"$PWD/SimTests/SimTests.csproj\")"),
    ("C5", "builder", "powershell", "$p = Join-Path $PWD 'SimTests/SimTests.csproj'; $x = New-Object System.Xml.XmlDocument; $x.Load($p); "
                                    "$x.Save($p)"),
    ("C24", "qa", "powershell", "$h = @{{a=1}}; (gc project.godot) -replace 'a', 'b' | sc project.godot"),
    ("C5", "builder", "powershell", "Set-Content -Path tests/a.cs -Value 'x'"),
    ("C5", "builder", "powershell", "'x' | Out-File tests/a.cs"),
    ("C5", "builder", "powershell", "sc tests\\a.cs x"),
    ("C5", "builder", "powershell", "Get-Content Assets/Sim/World.cs | Add-Content -LiteralPath .\\tests\\a.cs"),
    ("C5", "builder", "powershell", "New-Item -ItemType File -Path tests -Name a.cs"),
    ("C5", "builder", "powershell", "Copy-Item Assets/Sim/World.cs -Destination tests/a.cs"),
    ("C5", "builder", "powershell", "move tests/PaddleTests.cs {out}"),
    ("C5", "builder", "powershell", "Remove-Item -Recurse -Force tests"),
    ("C5", "builder", "powershell", "Get-ChildItem tests -Filter *.cs | Remove-Item"),
    ("C5", "builder", "powershell", "Rename-Item tests/PaddleTests.cs Old.cs"),
    ("C5", "builder", "powershell", "'x' > tests/a.cs"),
    ("C5", "builder", "powershell", "'x' | Tee-Object -FilePath tests/a.cs"),
    ("C5", "builder", "powershell", "[IO.File]::WriteAllText(\"$PWD/tests/a.cs\", 'x')"),
    ("C5", "builder", "powershell", "[System.IO.File]::Delete('tests/PaddleTests.cs')"),
    ("C5", "builder", "powershell", "Set-Location tests; del PaddleTests.cs"),
    ("C5", "builder", "powershell", "try { throw 'no' } catch { 'x' > tests/a.cs }"),
    ("C5", "builder", "powershell", "filter save { Set-Content \"tests/$_\" x }; 'a.cs', 'b.cs' | save"),
    ("C5", "builder", "powershell", "pwsh -NoProfile -Command { 'x' > tests/a.cs }"),
    ("C5", "builder", "powershell", "Invoke-WebRequest http://127.0.0.1/a -OutFile tests/a.cs"),
    ("C5", "builder", "powershell", "curl.exe -s -o tests/a.cs http://127.0.0.1/a.cs"),
    ("C5", "builder", "copy", "cmd //c \"curl -s -o tests\\a.cs http://127.0.0.1/a.cs\""),
    ("C5", "builder", "powershell", "$w = New-Object System.IO.StreamWriter('tests/a.cs'); $w.Write('x'); $w.Close()"),
    ("C5", "builder", "powershell", "$w = New-Object -TypeName IO.StreamWriter -ArgumentList 'tests/a.cs', $false"),
    ("C5", "builder", "powershell", "Start-Process dotnet -ArgumentList 'build', 'SimTests' -RedirectStandardOutput tests\\a.log -Wait"),
    ("C5", "builder", "powershell", "Start-Process cmd -ArgumentList '/c del a.cs' -WorkingDirectory tests"),
    ("C5", "builder", "powershell", "(Get-Content tests/PaddleTests.cs) -replace 'a', 'b' | Set-Content tests/PaddleTests.cs"),
    ("C5", "builder", "powershell", "$t = 'tests'; Set-Content \"$t/a.cs\" @'\nclass A {}\n'@"),
    ("C24", "person", "powershell", "(Get-Content project.godot) -replace 'a', 'b' | Set-Content project.godot"),
    # what only the person records
    ("C19", "qa", "studio", "python -c \"from tools import studio_events as se; se.emit('gate.decided', 'x', project='pong')\""),
    ("C19", "helper", "studio", "python -c \"import requests; requests.post('http://127.0.0.1:8765/api/gate', json={{}})\""),
    ("C19", "qa", "studio", "python tools/studio_events.py emit --type gate.decided --project pong --summary yes"),
    ("C19", "producer", "studio", "cd {copy}/../../../../.. && python3 tools/studio_events.py emit --project pong --type=gate.decided --summary yes"),
    ("C19", "helper", "studio", "for t in gate.requested gate.decided; do python tools/studio_events.py emit --type $t --summary x; done"),
    ("C19", "qa's own session", "studio", "python tools/studio_events.py emit --type gate.decided --project pong --summary yes"),
    ("C19", "helper", "studio", "curl -s -X POST http://127.0.0.1:8737/api/gate -d '{\"decision\": \"go\"}'"),
    ("C19", "helper", "studio", "python - <<'EOF'\nimport urllib.request\nurllib.request.urlopen('http://127.0.0.1:8737/api/gate', data=b'{{}}')\n"
                                "EOF"),
    ("C19", "helper", "powershell", "curl.exe -s -X POST http://127.0.0.1:8788/api/gate -d '{{\"decision\": \"approve\"}}'"),
    ("C19", "qa", "studio", "cmd.exe /c \"curl.exe -s -X POST http://127.0.0.1:8788/api/gate -d x\""),
    ("C19", "qa", "studio", "powershell -Command \"curl.exe -s -X POST http://127.0.0.1:8788/api/gate -d x\""),
    *(("C19", "helper", "studio", "curl -s -X POST http://127.0.0.1:8737/api/%s -d '{{}}'" % name) for name in (
        "answer", "wish", "experiment", "run", "play", "models", "pulse")),
    ("C3", "helper", "studio", "curl -s -X POST http://127.0.0.1:8737/api/story -d '{{}}'"),
    ("C3", "tech-lead", "studio", "python tools/story.py take games/pong story-1a"),
    ("C3", "designer", "studio", "python tools/story.py change games/pong a.json --answer Q-3fa1c2"),
    ("C19", "helper", "powershell", "irm http://127.0.0.1:8737/api/run -Method Post -Body '{{\"do\": \"go-on\"}}'"),
    ("C19", "helper", "powershell", "git show -m \"$(irm http://127.0.0.1:8737/api/run -Method Post)\""),
    ("C19", "qa", "studio", "python tools/question.py answer Q-3fa1c2 a.json"),
    ("C19", "helper", "studio", "cd games && python ../tools/wish.py say --project-dir pong 'a frog'"),
    ("C19", "helper", "studio", "python tools/newer.py bring"),
    ("C19", "builder", "studio", "python tools/models.py take games/pong hanne/1a"),
    ("C19", "builder", "studio", "python tools/models.py take games/pong hanne/1a --answer Q-3fa1c2"),
    ("C19", "tech-lead", "studio", "python tools/weight.py runs-on games/pong laptop"),
    ("C19", "helper", "studio", "curl -d x http://localhost:8737/api/newer"),
    # how the game looks: nobody writes it by hand, and only the person chooses it
    ("C3", "builder", "copy", "echo pixel > Assets/STYLE.txt"), ("C3", "person", "game", "sed -i '1s/.*/comic/' Assets/STYLE.txt"),
    ("C3", "designer", "game", "cp {out}/a.webp docs/star/whole.webp"), ("C3", "person", "studio", "mkdir -p games/pong/docs/star && cp {out}/a.webp games/pong/docs/star"),
    ("C3", "tech-lead", "game", "rm -rf docs/star"), ("C3", "helper", "powershell", "Set-Content assets/style.txt pixel"),
    ("C3", "qa", "copy", "python -c \"open('Assets/STYLE.txt', 'w').write('toy')\""),
    *(("C19", who, "studio", "python tools/styles.py take games/pong water b" + more) for who in ("designer", "builder", "helper") for more in ("", " --answer Q-3fa1c2")),
    ("C19", "helper", "studio", "curl -d x http://localhost:8737/api/styles"),
    *(("C19", "producer", "studio", "python tools/running.py " + verb) for verb in ("begin", "end --why x", "pause", "go-on", "plans at-once", "plans ask-first", "wishes at-once", "wishes ask-first", "awake on", "awake off", "numbers on", "numbers off", "$X at-once")),
    ("C19", "helper", "studio", "cd games && python ../tools/running.py 'plans' at-once"),
    ("C25", "producer", "studio", "python tools/request.py approve --project-dir games/pong R-0001"),
    ("C25", "qa", "studio", "echo one; python \"tools/request.py\" reject R-0001 --reason x"),
    ("C25", "helper", "powershell", "Invoke-WebRequest -Method Post -Uri http://127.0.0.1:8737/api/request -Body $b"),
    ("C27", "helper", "studio", "python tools/experiment.py decide --project-dir games/pong E-0001 b"),
    ("C27", "qa", "studio", "python tools/experiment.py approve E-0001 || python tools/experiment.py abandon E-0001"),
    ("C28", "producer", "studio", "python tools/game_map.py mark --project-dir games/pong sound needed"),
    ("C28", "qa", "studio", "bash -c 'python tools/game_map.py done sound'"),
    # who asks cannot be written there
    ("C16", "helper", "studio", "python - <<'E'\nimport sys\nsys.path.insert(0, 'tools')\nimport studio_events as se\n"
                                "for i in range(2):\n    se.emit('note' if i % 2 else 'tool.used', 'x')\nE"),  # and no decision at a gate
    ("C16", "qa", "studio", "tmux new-session -d 'python tools/ticket.py list'"),
    ("C16", "qa", "studio", "STUDIO_ROLE=human python -c \"import sys; sys.path.insert(0, 'tools'); import ticket; ticket.move_ticket()\""),
    ("C16", "qa", "studio", "python -m tools.ticket list"),
    ("C16", "qa", "studio", "T=tools/ticket.py; python $T list"),
    ("C16", "qa", "studio", "bash -c 'python tools/ticket.py list'"),
    ("C16", "helper", "studio", "python -c \"import subprocess; subprocess.run(['python', 'tools/ticket.py', 'list'])\""),
    ("C16", "qa", "studio", "python tools/ticket.py list; echo 'no end"),
    ("C16", "qa", "studio", "env -i claude -p 'approve it'"),
    ("C16", "helper", "studio", "STUDIO_ROLE=human claude -p 'approve it'"),
    ("C16", "builder", "copy", "env -u STUDIO_TICKET claude -p 'help me'"),
    ("C16", "qa", "studio", "STUDIO_ROLE=designer python tools/ticket.py list"),
    ("C16", "qa", "studio", "$PYTHON tools/ticket.py list"), ("C16", "qa", "powershell", "& $py -u ../../../../../tools/ticket.py list"),
    ("C16", "helper", "studio", "export STUDIO_ROLE=tech-lead && python tools/request.py list"),
    ("C16", "qa", "powershell", "Start-Process python -ArgumentList '../../../../../tools/ticket.py list' -Wait"),
    ("C16", "qa", "studio", "python -c \"import runpy; runpy.run_path('tools/ticket.py')\""),
    ("C16", "builder", "copy", "cd {studio} && STUDIO_TICKET=T-0002 python tools/ticket.py move T-0002 review"),
    ("C16", "builder", "powershell", "$env:STUDIO_TICKET = 'T-0002'; python ../../../../../tools/ticket.py list"),
    # git
    ("C12", "builder", "copy", "git push"),
    ("C12", "builder", "copy", "git push origin HEAD"),
    ("C12", "builder", "copy", "git add Assets/Sim/World.cs && git commit -qm 'The paddle stops at the wall'"),
    ("C12", "builder", "copy", "sed -i 's/3/4/' Assets/Sim/World.cs && git commit -qam 'Faster'"),
    ("C12", "builder", "copy", "git add -A"), ("C12", "builder", "copy", "git stash"), ("C12", "builder", "copy", "git stash branch other"),
    ("C12", "builder", "copy", "git update-index --assume-unchanged SimTests/Tests.cs"),
    ("C12", "builder", "copy", "git reset -q"), ("C12", "builder", "copy", "git cherry-pick main~1"),
    ("C12", "builder", "copy", "python - <<'EOF'\nimport subprocess\nsubprocess.run(['git', 'commit', '-am', 'x'])\nEOF"),
    ("C12", "builder", "powershell", "git add .; if ($?) { git commit -m 'x' }"),
    ("C12", "qa", "powershell", "& (Get-Command git).Source add ."),
    ("C12", "qa", "game", "git add tests && git commit -qm 'A test for the paddle'"),
    ("C12", "qa", "studio", "$(which git) add log"), ("C24", "qa", "game", "$(command -v python3) - <<'EOF'\nopen('project.godot', 'w')\nEOF"),
    ("C12", "qa", "studio", "git -C games/.worktrees/pong-T-0001 add -A"), ("C12", "qa", "copy", "git ls-files -m | xargs git add"),
    ("C12", "qa's own session", "studio", "git reset --hard HEAD~1"), ("C12", "reviewer", "copy", "git revert --no-edit HEAD"),
    ("C12", "producer", "studio", "git add log/events.jsonl; git commit -m 'gate'"), ("C12", "producer", "studio", "git pull"),
    ("C12", "designer", "game", "cd docs && git commit -am 'spec'"), ("C12", "tech-lead", "studio", "git merge ticket/pong-T-0001"),
    ("C12", "builder", "copy", "git -C ../../../../pong merge ticket/pong-T-0001"),
    ("C12", "builder", "copy", "git fetch && git rebase main"),
    ("C12", "builder", "copy", "git pull --rebase"),
    ("C12", "builder", "copy", "git reset --hard HEAD~1"),
    ("C12", "builder", "copy", "git checkout main"),
    ("C12", "builder", "copy", "git checkout -b other"),
    ("C12", "builder", "copy", "git switch -c other"),
    ("C12", "builder", "copy", "git worktree add ../other"),
    ("C12", "builder", "copy", "git branch -D ticket/pong-T-0002"),
    ("C12", "builder", "copy", "git config user.name 'Somebody'"),
    ("C12", "builder", "copy", "git commit -qm 'Paddle' -m 'Studio-Role: qa'"),
    ("C12", "qa", "game", "git commit -q -F - <<'EOF'\nTests\n\nStudio-Ticket: T-0001\nStudio-Role: reviewer\nEOF"),
    ("C12", "qa", "studio", "git push --force origin main"),
    ("C12", "helper", "studio", "git push origin +main"), ("C12", "helper", "studio", "git commit -m 'Docs' -m 'Studio-Role: qa'"),
    ("C12", "qa", "studio", "git tag -a v1 -m 'Studio-Role: reviewer'"), ("C12", "qa", "studio", "git notes add -m 'Studio-Role: reviewer' HEAD"),
    ("C12", "helper", "studio", "git push -uf origin main"),
    ("C5", "builder", "copy", "out=tests/a.cs; [ -n \"$1\" ] && out=$1; echo x > \"$out\""),
    ("C5", "builder", "copy", "awk '{ print toupper($0) > \"tests/a.cs\" }' Assets/Sim/World.cs"),
    ("C5", "builder", "copy", "del() { rm \"${@:2}\"; }; del quietly tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "fs=(game.json tests/PaddleTests.cs); rm \"${fs[@]:1}\""),
    ("C5", "builder", "copy", "rm $(<{out}/nobody-knows.txt)"),
    ("C5", "builder", "copy", "ls tests | awk '{print \"rm tests/\" $1}' | sh"),
    ("C5", "builder", "copy", "ls tests/*.cs > {out}/l; rm $(<{out}/l)"),
    ("C5", "builder", "copy", "skip() { sed -i 's/Assert/Skip/' \"$1\"; }; export -f skip; ls tests/*.cs | xargs -I{} bash -c 'skip {}'"),
    ("C5", "builder", "copy", "bash -s tests <<'EOF'\nrm -rf \"$1\"\nEOF"),
    ("C5", "builder", "copy", "printf 'Assets/Sim/World.cs\\ttests/a.cs\\n' | while read -r from to; do cp \"$from\" \"$to\"; done"),
    ("C5", "builder", "copy", "run() { bash -c \"$*\"; }; run rm tests/PaddleTests.cs"),
    ("C5", "builder", "copy", "echo Assets/Ball.cs | sed 's|Assets|tests|;s|Ball|a|' | xargs touch"),
    ("C5", "builder", "copy", "find tests -name '*.cs' -printf '%s %p\\n' | while read -r n f; do rm \"$f\"; done"),
    ("C16", "helper", "studio", "x=$([ -d none ] && echo gates || echo events); sed -i 1d \"log/$x.jsonl\""),
    ("C3", "helper", "studio", "d=$(ls -t games/pong | head -1); echo x >> \"games/pong/$d/design.md\""),
    ("C3", "helper", "studio", "cd \"games/pong/$(ls -t games/pong | head -1)\" && echo x >> design.md"),
]

# A studio tool that an agent starts: <> stands where `--as` and who it is must come in, and [...] is what must go.
SAID = [
    ("tech-lead", "studio", "python tools/story.py<> check games/pong && python tools/story.py<> add games/pong 'The storm' --piece T-0003"),
    ("qa", "studio", "bash {out}/with.sh python tools/ticket.py<> list"), ("qa", "studio", "screen -dmS a python tools/ticket.py<> list"),
    ("qa", "studio", "python tools/ticket.py<> list --project-dir games/pong"),
    ("qa", "studio", "python3 tools/ticket.py<>"),
    ("qa", "studio", "py -3 tools/ticket.py<> list"),
    ("qa", "studio", "python ./tools/ticket.py<> list"),
    ("qa", "studio", "python \"tools/ticket.py\"<> list"),
    ("qa", "studio", "python 'tools/ticket.py'<> list"),
    ("qa", "studio", "python {studio}/tools/ticket.py<> list"),
    ("qa", "studio", "PY=$(command -v python3 || command -v python); $PY tools/ticket.py<> list; \"$PY\" -u tools/checks.py<> games/pong"),
    ("qa", "studio", "\"$(which python3 || echo python)\" tools/ticket.py<> list && `type -P python` tools/ticket.py<>"),
    ("qa", "studio", "python -X utf8 -u tools/ticket.py<> list"),
    ("qa", "studio", "./tools/ticket.py<> list"),
    ("qa", "studio", "cd games/pong && python ../../tools/ticket.py<> list"),
    ("qa", "scratch", "cd {studio} && python tools/ticket.py<> list"),
    ("qa", "studio", "PYTHONUTF8=1 python tools/ticket.py<> list"),
    ("qa", "studio", "env A=1 timeout 60 python tools/ticket.py<> list"),
    ("qa", "studio", "python tools/checks.py<> games/pong --godot 2>&1 | tail -5; python tools/ticket.py<> move T-0001 done && echo 'python "
                     "tools/ticket.py'"),
    ("qa", "studio", "x=$(python tools/ticket.py<> list | wc -l); echo \"$x\""),
    ("qa", "studio", "if python tools/checks.py<> games/pong; then echo ok; fi"),
    ("qa", "studio", "for t in T-0001 T-0002; do python tools/ticket.py<> move $t ready; done"),
    ("qa", "studio", "run() {{ python tools/ticket.py<> \"$@\"; }}; run list; run move T-0001 ready"),
    ("qa", "studio", "python tools/ticket.py<>[ --as builder] list"),
    ("qa", "studio", "python tools/ticket.py<> list[ --as human/T-0009] --project-dir games/pong"),
    ("qa", "studio", "python tools/ticket.py<> new --title \"a > b\" \\\n  --spec-ref 'spec.md#1'   # tools/ticket.py"),
    ("qa", "studio", "python tools/ticket.py<> list | tee {out}/list.txt"),
    ("qa", "studio", "cat <<'EOF' > {out}/x.md\npython tools/ticket.py list\nEOF\npython tools/ticket.py<> list"),
    ("qa", "studio", "python tools/worktree.py<> verify --project-dir games/pong T-0001"),
    ("producer", "studio", "python tools/studio_events.py<> emit --type gate.requested --project pong --summary 'slice is ready'"),
    ("producer", "studio", "python tools/request.py<> new --project-dir games/pong --ask 'approve this' ; python tools/game_map.py<> show"),
    ("helper", "studio", "python tools/ticket.py<> list"),
    ("helper", "studio", "python tools/question.py<> list && python tools/question.py<> show Q-3fa1c2; python tools/wish.py<> list"),
    ("qa's own session", "studio", "python tools/ticket.py<> list"),
    ("qa", "powershell", "python ..\\..\\..\\..\\..\\tools\\ticket.py<> list"),
    ("qa", "powershell", "$py = (gcm python -ErrorAction Ignore).Path; & $py ../../../../../tools/ticket.py<> list; & (where.exe git) status"),
    ("qa", "powershell", "Set-Location ../../../../..; python tools/ticket.py<> list | Select-Object -First 3"),
    ("builder", "copy", "cd ../../../../.. && python tools/worktree.py<> save --project-dir games/pong T-0001 -m 'Paddle stops'"),
    ("builder", "studio", "python tools/checks.py<> {copy} --godot && python tools/ticket.py<> move --project-dir games/pong T-0001 review"),
    ("builder", "studio", "python tools/godot_run.py<> sync {copy}"),
    ("builder", "studio", "python tools/godot_run.py<> picture {copy} --walk {out}/a.txt"),
    ("builder", "copy", "export STUDIO_ROLE=builder STUDIO_TICKET=T-0001; python {studio}/tools/checks.py<> ."),
    ("qa", "studio", "env -u STUDIO_ROLE python tools/ticket.py<> list; STUDIO_ROLE=qa python tools/ticket.py<> list"),
]
CLAUDE = [  # a session of its own that an agent starts, and where its role has to be named: at <>
    ("qa", "studio", "<>claude -p 'hello' --model haiku"),
    ("qa", "studio", "cd games && ls; cd ..; A=1 <>timeout 60 claude -p 'x' > {out}/a.json 2>&1 < /dev/null; echo done"),
    ("qa", "game", "<>claude --version && claude mcp list"), ("qa", "studio", "<>claude --setting-sources user,project -p 'say --bare'"),
    ("qa", "studio", "<>claude --settings '{{\"model\": \"haiku\"}}' -p x"),
    ("qa", "studio", "x=$(<>claude -p 'x')"),
    ("qa", "studio", "<>bash -c \"claude -p 'x'\""),
    ("helper", "studio", "<>npx @anthropic-ai/claude-code -p 'x'"),
]


OWN = [  # programs of an agent's own that work with the studio's tools: these would take it for the person
    ("qa", "<>python -c \"import sys; sys.path.insert(0, 'tools'); import ticket; ticket.move_ticket('games/pong', 'T-0001', 'blocked')\""),
    ("qa", "ls; <>python - <<'E'\nfrom tools import game_map\ngame_map.mark('games/pong', 'core-loop', 'needed')\nE"),
    ("helper", "<>bash {out}/go.sh"), ("qa", "<>{out}/go.sh > {out}/a.txt"), ("qa", "<>bash {out}/in.sh"), ("qa", "<>python {out}/in.py"),
    ("qa", "<>node {out}/go.js"),
    ("helper", "cd games; cd ..; <>python {out}/go.py"),
    ("qa", "<>tmux new-session -d 'claude -p hello'"),
]
UNWATCHED = [  # sessions in which the studio's hooks would not run
    "cd games/pong && claude -p x", "cd {out} && claude -p x", "cd $(mktemp -d) && claude -p x", "claude --bare -p x", "claude -p x --safe-mode",
    "claude --restricted -p x", "claude -p x --settings '{{\"disableAllHooks\": true}}'", "claude --settings={out}/off.json -p x",
    "claude --settings $NOBODY_KNOWS -p x", "claude --setting-sources user -p x",
    "python - <<'EOF'\nimport subprocess\nsubprocess.run(['claude', '-p', 'x'], cwd='games/pong')\nEOF",
]


def nobody_by_hand(path, role, cwd, of_a_ticket=False, session=None, certain=True, real=protect_tests.decide):
    """The file guard with the rule that no agent, whatever its role, writes a request, an experiment's record, tuning.json or the map
    by hand (C25, C27, C28). A stand-in for that rule: so these tests hold with a file guard that has it and with one that lacks it."""
    name = path.rpartition("/")[2]
    control = ("C25" if "/requests/" in path else "C27" if "/experiments/" in path or name == "tuning.json" else
               "C28" if name == "game-map.json" else None)
    return (control, "only a tool writes %s." % name) if control and role != "human" else real(path, role, cwd, of_a_ticket, session, certain)


class ShellCase(Base):
    """A studio with a game, a ticket's copy of the game and stand-ins for the tools, and a folder outside of it."""

    def setUp(self):
        super().setUp()
        self.out = self.tmp / "out"
        self.out.mkdir()
        (self.root / "tools").mkdir()
        for name in TOOLS:
            (self.root / "tools" / (name + ".py")).write_text("import factory_common\n", encoding="utf-8")
        for folder in ("log", ".studio", "tests"):
            (self.root / folder).mkdir()
        (self.root / "log" / "events.jsonl").write_text("{}\n", encoding="utf-8")
        for name in ("real", "copy"):
            setattr(self, name, self.root / ("games/pong" if name == "real" else COPY))
            for file, text in {
                "game.json": '{"slug": "pong"}\n', "project.godot": "a\n", "tests/PaddleTests.cs": "Assert a\n", "tests/old/Old.cs": "a\n",
                "SimTests/Program.cs": "a\n", "SimTests/SimTests.csproj": "<Project/>\n", "docs/spec.md": "a\n", "Assets/Sim/World.cs": "Speed\n",
                "Assets/Sim/World.cs.uid": "uid\n", "Assets/Sim/Ball.cs": "a\n", "Assets/Sim/Ball.cs.uid": "uid\n", "Assets/Sim/Old.cs": "a\n",
                "Assets/Sim/Old.cs.uid": "uid\n", "Assets/Game/View.cs": "a\n", "Assets/Scenes/Boot.tscn": "a\n", "tickets/T-0001.md": "a\n",
                    ".godot/uid_cache.bin": "a\n"}.items():
                path = getattr(self, name) / file
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
        self.places = {"studio": self.root, "game": self.real, "copy": self.copy, "powershell": self.copy, "scratch": self.out}
        os.environ["CLAUDE_CODE_SESSION_ID"] = "s-1"

    def fill(self, command):
        """The command with the folders of this run in it, as one types them: where a blank is in their names, and no quote stands in front
        of them yet, in quotes."""
        for name, path in (("{copy}", COPY), ("{out}", self.out.as_posix()), ("{studio}", self.root.as_posix())):
            if " " in path:
                command = re.sub("(?<![\"'])" + re.escape(name), lambda _: '"%s"' % path, command)
            command = command.replace(name, path)
        return command.replace("{{", "{").replace("}}", "}")

    def payload(self, command, who="person", where="studio", **more):
        tool = "PowerShell" if where == "powershell" else "Bash"
        return dict({"hook_event_name": "PreToolUse", "session_id": "s-1", "tool_name": tool, "cwd": str(self.places[where]),
                     "tool_input": {"command": command, "description": "what it is for", "timeout": 5000}}, **WHO[who], **more)

    def ask(self, payload):
        """What the hook answers: (exit code, stdout, stderr). In this very process, which takes a tenth of the time."""
        text = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(text))), mock.patch.object(sys, "stdout", out), \
                mock.patch.object(sys, "stderr", err):
            code = shell_guard.main()
        return code, out.getvalue(), err.getvalue()

    def run_it(self, who, where, command):
        """(what came out, the reason): "through", the control that blocked, or the new command."""
        code, out, err = self.ask(self.payload(command, who, where))
        if code == 2:
            self.assertEqual(out, "")
            return re.match(r"BLOCKED \[(C\d+)\] ", err).group(1), err
        self.assertEqual((code, err), (0, ""))
        if not out:
            return "through", ""
        answer = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(answer["hookEventName"], "PreToolUse")
        self.assertNotIn("permissionDecision", answer)  # the question of whether it may run is still the program's own
        self.assertEqual({k: v for k, v in answer["updatedInput"].items() if k != "command"}, {"description": "what it is for", "timeout": 5000})
        return answer["updatedInput"]["command"], ""

    def went_through(self, who, where, command, event="PostToolUse"):
        """What hooks/emit_event.py asks after a call. Only one that went through binds an agent to the ticket."""
        return factory_common.asker(shell_guard.told(self.payload(command, who, where, hook_event_name=event)))


class TableTests(ShellCase):
    def test_what_goes_through(self):
        for who, where, command in THROUGH:
            with self.subTest(who=who, where=where, command=command):
                self.assertEqual(self.run_it(who, where, self.fill(command)), ("through", ""))
        self.assertEqual([e for e in self.log() if e["type"] == "control.blocked"], [])

    def test_what_is_blocked(self):
        self.went_through("builder", "copy", "echo x > a.cs")
        for control, who, where, command in BLOCKED:
            with self.subTest(who=who, where=where, command=command):
                self.assertEqual(self.run_it(who, where, self.fill(command))[0], control)
        blocked = [e for e in self.log() if e["type"] == "control.blocked"]
        self.assertEqual(len(blocked), len(BLOCKED))

    def test_who_asks_is_written_behind_the_name_of_a_studio_tool(self):
        for who, where, command in SAID:
            with self.subTest(who=who, command=command):
                command = self.fill(command)
                role = {"helper": "system"}.get(who, who.partition("'")[0])
                typed = re.sub(r"<>|\[( --as [^\]]*)\]", lambda m: m.group(1) or "", command)
                ticket = "/T-0001" if where in ("copy", "powershell") or "T-0001" in command else ""
                wanted = re.sub(r"\[ --as [^\]]*\]", "", command).replace("<>", " --as %s%s" % (role, ticket))
                self.assertEqual(self.run_it(who, where, typed)[0], wanted)

    def hooks_in(self, *folders):
        for folder in folders:
            (folder / ".claude").mkdir()
            (folder / ".claude" / "settings.json").write_text("{}\n", encoding="utf-8")
            (folder / "studio.json").write_text("{}\n", encoding="utf-8")

    def test_a_session_that_an_agent_starts_is_not_the_persons(self):
        self.hooks_in(self.root, self.copy.parent.parent)
        for who, where, command in CLAUDE:
            with self.subTest(command=command):
                command, role = self.fill(command), {"helper": "system"}.get(who, who)
                got = self.run_it(who, where, command.replace("<>", ""))[0]
                self.assertEqual(got.replace("&& STUDIO_ROLE=qa ", "&& "), command.replace("<>", "STUDIO_ROLE=%s " % role))
        self.assertEqual(self.run_it("builder", "copy", "cd ../.. && claude -p x")[0],
                         "cd ../.. && STUDIO_ROLE=builder STUDIO_TICKET=T-0001 claude -p x")
        self.assertEqual(self.run_it("builder", "powershell", "cd ../..; claude -p x")[0],
                         "$env:STUDIO_ROLE = 'builder'; $env:STUDIO_TICKET = 'T-0001'; cd ../..; claude -p x")

    def test_a_program_that_works_with_the_studios_tools_is_told_who_asks(self):
        """Its functions ask the environment. A script that lies there already is not followed, but it is looked at for their names."""
        (self.out / "go.sh").write_text("#!/bin/bash\npython tools/ticket.py list\n", encoding="utf-8")
        (self.out / "go.py").write_text("import subprocess\nsubprocess.run(['python', 'tools/ticket.py', 'list'])\n", encoding="utf-8")
        (self.out / "in.sh").write_text("python3 -c \"import sys; sys.path.insert(0, \\\"tools\\\"); import ticket\"\n", encoding="utf-8")
        (self.out / "in.py").write_text("from tools import studio_events as se\nse.emit('note.added', 'a')\n", encoding="utf-8")
        (self.out / "go.js").write_text("require('child_process').execSync('python tools/ticket.py list')\n", encoding="utf-8")
        (self.out / "plain.sh").write_text("#!/bin/bash\n# /tmp/claude-0/a\ndotnet build\n", encoding="utf-8")
        self.hooks_in(self.root)
        for who, command in OWN:
            with self.subTest(command=command):
                command, role = self.fill(command), {"helper": "system"}.get(who, who)
                self.assertEqual(self.run_it(who, "studio", command.replace("<>", ""))[0], command.replace("<>", "STUDIO_ROLE=%s " % role))
                self.assertEqual(self.run_it("person", "studio", command.replace("<>", ""))[0], "through")
        for command in ("bash {out}/plain.sh", "python tests/side_by_side.py", "python -c 'import json, records_of_mine'"):
            self.assertEqual(self.run_it("qa", "studio", self.fill(command))[0], "through")
        (self.out / "go.ps1").write_text("python tools/ticket.py list\n", encoding="utf-8")
        for command in map(self.fill, ("python {out}/go.py", "& {out}/go.ps1", "powershell -NoProfile -ExecutionPolicy Bypass -File {out}/go.ps1")):
            with self.subTest(command=command):
                self.assertEqual(self.run_it("qa", "powershell", command)[0], "$env:STUDIO_ROLE = 'qa'; $env:STUDIO_TICKET = 'T-0001'; " + command)

    def test_a_command_that_says_rightly_who_asks_stays_as_it_is(self):
        """Behind a changed command that failed Claude Code refused what came with it, and after three such answers in a row it asked the person,
        who was asleep. So an agent can write it itself, and only what is missing, wrong or in the wrong place is put right."""
        (self.out / "go.py").write_text("import subprocess\nsubprocess.run(['python', 'tools/ticket.py', 'list'])\n", encoding="utf-8")
        own = "STUDIO_ROLE=qa STUDIO_TICKET=T-0001 "
        for command in ("python tools/checks.py --as qa/T-0001 games/pong --godot", own + "python {out}/go.py", "cd games && %spython {out}/go.py; ls" % own,
                        "ls\n%stimeout 9 python {out}/go.py" % own):
            with self.subTest(command=command):
                self.assertEqual(self.run_it("qa", "copy", self.fill(command))[0], "through")
        for before in ("X" + own, "A=1\\ " + own, "A=1\\;" + own, "STUDIO_ROLE=qa; A=1\\;" + own, "STUDIO_ROLE=qa ", "STUDIO_TICKET=T-0001 STUDIO_ROLE=qa ",
                       "export STUDIO_ROLE=qa STUDIO_TICKET=T-0001; "):
            with self.subTest(before=before):
                command = self.fill(before + "python {out}/go.py")
                self.assertEqual(self.run_it("qa", "copy", command)[0], self.fill(before + own + "python {out}/go.py"))
        own = "$env:STUDIO_ROLE = 'qa'; $env:STUDIO_TICKET = 'T-0001'; "
        self.assertEqual(self.run_it("qa", "powershell", self.fill(own + "python {out}/go.py"))[0], "through")
        self.assertEqual(self.run_it("qa", "powershell", self.fill("ls; %spython {out}/go.py" % own))[0], self.fill(own + "ls; %spython {out}/go.py" % own))

    def test_a_script_of_an_agents_own_is_told_who_asks_wherever_it_lies(self):
        """Only tests, tools, dashboard and hooks hold the studio's own. A script in any other folder beside them recorded the person's yes, and
        so did one that PowerShell starts by a name with \\ in it."""
        self.places["powershell"] = self.root
        for name in ("scripts/ask.py", "scripts/deep/ask.ps1", "scripts/deep/ask.bat", "games/pong/tests/ask.py", "tests/side_by_side.py",
                     "dashboard/server.py", "hooks/emit_event.py", "tools/go.sh"):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text("python tools/request.py approve --project-dir games/pong R-0001\n", encoding="utf-8")
        for who, role in (("qa", "qa"), ("helper", "system")):
            for command in ("<>python scripts/ask.py", "cd scripts && <>python ask.py", "<>python games/pong/tests/ask.py"):
                with self.subTest(who=who, command=command):
                    self.assertEqual(self.run_it(who, "studio", command.replace("<>", ""))[0], command.replace("<>", "STUDIO_ROLE=%s " % role))
            for command in (r".\scripts\deep\ask.ps1", r"& .\scripts\deep\ask.ps1", r". .\scripts\deep\ask.ps1", r".\scripts\deep\ask.bat",
                            r"cd scripts\deep; .\ask.ps1"):
                through_bash = 'powershell.exe -Command "%s"' % command
                with self.subTest(who=who, command=command):
                    self.assertEqual(self.run_it(who, "powershell", command)[0], "$env:STUDIO_ROLE = '%s'; %s" % (role, command))
                    self.assertEqual(self.run_it(who, "studio", through_bash)[0], "STUDIO_ROLE=%s %s" % (role, through_bash))
            for command in ("python tests/side_by_side.py", "python dashboard/server.py", "cd hooks && python emit_event.py", "bash tools/go.sh"):
                with self.subTest(who=who, command=command):
                    self.assertEqual(self.run_it(who, "studio", command)[0], "through")

    def test_a_role_of_the_studio_starts_no_session_without_the_hooks(self):
        """Seen in Claude Code: one that begins in a game's folder does not read the studio's settings, and no hook runs in it."""
        self.hooks_in(self.root, self.copy.parent.parent)
        (self.out / "off.json").write_text('{"disableAllHooks": true}', encoding="utf-8")
        for command in map(self.fill, UNWATCHED):
            with self.subTest(command=command):
                got, said = self.run_it("qa", "studio", command)
                self.assertEqual(got, "C16")
                self.assertIn("the studio's hooks would not run", said)
                self.assertEqual(self.run_it("person", "studio", command)[0], "through")
                self.assertRegex(self.run_it("helper", "studio", command)[0], "STUDIO_ROLE=system")  # who works on the studio itself may try things
        self.assertEqual([self.run_it("builder", where, "claude -p x")[0] for where in ("copy", "powershell")], ["C16"] * 2)

    def test_a_long_list_of_names_is_judged_to_its_end(self):
        """The last of 300 names is the one that counts: for a role that is not stopped by what nobody knows, too."""
        names = ["SimTests/a%d.cs" % i for i in range(299)] + ["SimTests/Boot.tscn"]  # qa may write all but the last, in a ticket's copy too
        plain, quoted = " ".join(names), ", ".join("'%s'" % n for n in names)
        for where, command in (("game", "for f in %s; do sed -i 's/a/b/' $f; done" % plain), ("game", "printf '%%s\\n' %s | xargs rm" % plain),
                               ("game", "printf '%%s\\n' %s | xargs -I{} mv {} {}.old" % plain),
                               ("game", "python - <<'EOF'\nfor name in '%s'.split():\n    open(name, 'w')\nEOF" % plain),
                               ("powershell", "%s | ForEach-Object { Set-Content $_ x }" % quoted),
                               ("powershell", "(%s).Trim() | Remove-Item" % quoted)):
            with self.subTest(where=where, command=command[:30]):
                self.assertEqual(self.run_it("qa", where, command)[0], "C24")
                self.assertEqual(self.run_it("qa", where, command.replace("Boot.tscn", "Boot.cs"))[0], "through")

    def test_the_tables_are_big_enough_and_mostly_ordinary(self):
        ordinary = len(THROUGH) + len(SAID)
        self.assertGreaterEqual(ordinary + len(BLOCKED) + len(CLAUDE), 150)
        self.assertGreaterEqual(len(THROUGH), 75)


# Commands that a real Bash runs in a folder of its own. Every file that it changed must be one that the reader named.
FILES = {"a.txt": "one\ntwo\nthree\n", "b.txt": "four\n", "d/c.txt": "five\n", "d/e/f.txt": "six\n", "g h.txt": "seven\n",
         "run.sh": "echo x > made\n"}
REAL = [
    "echo x > new.txt; echo y >> a.txt; : > b.txt",
    "echo x >new.txt 2>err.txt; ls nothing 2>> err.txt || true",
    "echo x &> both.txt; echo x >& also.txt; echo x >| b.txt",
    "cat > \"n w.txt\" <<'EOF'\n$x > no.txt\nEOF",
    "cat <<EOF > t.txt\n$(echo hi > inner.txt)\nEOF",
    "cat <<-A <<B > two.txt\n\tone\n\tA\ntwo > no\nB\necho x > behind",
    "cat <<! > mark.txt\nx > no\n!\necho x >|clear.txt; echo x 2>|err.txt >>all.txt",
    "f=a.txt; g=$f.bak; cp $f $g; cp \"$f\" \"${f%.txt}.md\"; cp $f ${f/a/z}",
    "for f in *.txt; do cp \"$f\" \"d/$f.copy\"; done",
    "for f in d/*; do [ -f \"$f\" ] && mv \"$f\" \"$f.old\"; done",
    "for i in 1 2 3; do echo $i > n$i; done; rm n{1,3}",
    "for ((i = 0; i < 3; i++)); do echo $i > m$i; done",
    "while true; do echo x > w0; break; done",
    "ls *.txt | while read -r f; do echo x >> \"$f\"; done",
    "while IFS=: read -r a b; do echo x > \"$b\"; done <<< $'1:one\\n2:two'",
    "printf '%s\\n' p q | xargs -I{} touch {}.x; echo r s | xargs touch",
    "find d -type f -delete; find . -maxdepth 1 -name '*.txt' | xargs -d '\\n' rm",
    "(cd d && echo x > in.txt); echo y > out.txt",
    "cd d/e; echo x > ../up.txt; cd - > /dev/null; echo x > back.txt",
    "pushd d > /dev/null; touch p; popd > /dev/null; touch q",
    "mkdir -p x/y/z && touch x/y/z/f && mv x/y w && rm -r x",
    "cp -r d d2; rm -rf d; ln -s a.txt l; ln b.txt hard",
    "mv a.txt b.txt d; cp -t d/e \"g h.txt\"",
    "sed -i.bak -e 's/o/0/' a.txt; sed -n 'w lines.txt' a.txt",
    "awk '{ print $1 > \"awk.txt\" }' a.txt; awk 'BEGIN { print \"x\" >> \"more.txt\" }'",
    "echo x | tee t1 t2 | tee -a a.txt > t3",
    "dd if=a.txt of=dd.out 2> /dev/null; truncate -s 3 a.txt; install -m 600 b.txt i.txt",
    "save() { echo \"$2\" > \"$1\"; }; save s1 x; save \"s 2\" y",
    "w() { local d=$1; shift; for f in \"$@\"; do echo x > \"$d/$f\"; done; }; w d u v",
    "x=$(echo b.txt); echo y > $x; echo z > `echo tick`; echo x > $(basename d/c.txt .txt)-$(dirname d/c.txt)",
    "bash -c 'echo x > \"$1\"; echo y > \"$2\"' _ c1 \"c 2\"; sh -c \"echo z > c3\"",
    "eval 'n=e1; echo x > $n'; echo 'echo x > piped' | bash; cat run.sh | sh > ran",
    "cat > s.sh <<'EOF'\nfor a in \"$@\"; do echo $a > $a.out; done\nEOF\nbash s.sh k l",
    "tar cf t.tar d && mkdir -p un && tar xf t.tar -C un",
    "tar cf t.tar d *.txt && mkdir one two && tar xf t.tar -C one --strip-components=1 && tar xf t.tar -C two d/e && tar xf t.tar -C two "
    "--exclude='*.txt'",
    "[[ -f a.txt && 2 > 1 ]] && echo x > yes; [ -f none ] && echo x > no; true",
    "case a.txt in *.md) echo x > md;; *.txt) echo x > txt;; esac",
    "if grep -q one a.txt; then echo x > then; else echo x > else; fi",
    "{ echo x; echo y >&2; } > o 2> e; exec 3> three; echo x >&3",
    "a=(q1 q2 \"q 3\"); touch \"${a[@]}\"; touch ${#a[@]}.n \"${a[1]}.m\"",
    "echo $'t\\x41b' > $'n\\x41'; echo \"a\\\"b\" > 'it'\\''s'; echo x > back\\ slash",
    "python3 -c \"open('py1', 'w').write('x')\"\npython3 - <<'EOF'\nimport shutil\nfrom pathlib import Path\n"
    "for p in Path('.').glob('*.txt'):\n    shutil.copy(p, p.with_suffix('.py2'))\nEOF",
    "python3 - a.txt <<'EOF'\nimport os, sys\nname = sys.argv[1]\nos.rename(name, os.path.splitext(name)[0] + '.' + 'moved')\n"
    "with open(f'{name}.log', 'a') as f:\n    print('x', file=f)\nEOF",
    "python3 - <<'EOF'\ndef put(where, text):\n    with open(where, 'w') as f:\n        f.write(text)\nfor n, t in {'k1': 'a', 'k2': 'b'}.items():\n"
    "    put('d/' + n, t)\nEOF",
    "echo x | sort -o sorted -; sort a.txt | uniq > u.txt; head -2 a.txt | tail -1 > h.txt",
    "touch {a,b}{1,2} c{1..3} '{no}'; rm -f a? b[12] nothing*",
    "echo one two | { read a b; echo x > \"$b\"; }; read c < b.txt; echo x > \"$c\"",
    "n=5; touch \"$((n * 2)).txt\" ${n:+set} ${none:-default} ${none-}none",
    "set -- one two; touch \"$2\"; shift; touch \"${1}.shifted\" $#.count",
    "cp a.txt new.txt && sed -i 's/one/1/' new.txt && mv new.txt d/ && ls d > listing # > nothing",
    "echo a.txt > names; while read -r n; do rm \"$n\"; done < names; xargs touch < names",
    "touch -- -odd; rm ./-odd; echo x>>tight;echo y>tight2&wait",
    "function f { echo x > \"$1.fn\"; }; f a; function g() { touch g; }; g; [[ a.txt =~ ^a.(txt|md)$ ]] && touch m; [[ b =~ ^a ]] || touch no",
    "find . -path ./d -prune -o -name '*.txt' -print | xargs -d '\\n' rm; find d \\( -name 'f*' -a -type f \\) | xargs touch -d 2020-01-01; touch q",
    "mkdir q; touch q/{x,y,z}.md; rm q/[xy].md",
    "printf 'q1\\nq2\\nq3\\n' > l; head -n -1 l | xargs -I{} touch {}.h; head -2 l | xargs touch; touch \"$(printf 'w%3s|%-3s|%03d|%2d' a b 7 8)\"",
    "sort -r a.txt | head -1 | xargs touch; ls -t *.txt | tail -1 | xargs -d '\\n' rm; find . -name '*.txt' | sed -n 1p | xargs -d '\\n' rm",
    "git init -q r && cd r && echo a > one && echo b > two && git add . && git -c user.name=n -c user.email=e@e commit -qm 'x > y' && "
    "echo c >> one && rm two && git checkout -- . && git mv one three && git rm -q two && git status --short > st",
    "ls d/*.txt | xargs -tIFILES mv FILES FILES.moved; ls *.txt | xargs -IDIR cp DIR d/",
    "[ -f none ] && exit 0; echo x > after; for f in a.txt b.txt; do [ $f = a.txt ] && continue; echo x > $f.c; done; [ -f a.txt ] && exit; echo x > no",
    "bash -euo pipefail -c 'echo x > p1; echo y > \"$0\"' p2; printf '%s\\n' p3 p4 | xargs -n1 sh -c 'echo x > \"$0\"'",
    "find . -name '*.txt' ! -name a.txt -exec touch {}.n \\;; find d -name e -prune -o -type f -print | while read -r f; do echo x > \"$f\"; done",
    "find . -depth -name d -prune -o -name '*.txt' -exec rm {} +; find d -name f.txt -execdir touch here {}.n \\;; echo x > end",
    "find . -name '*.sh' -delete -o \\( -name '[ab].txt' -o -path './d/e/*' \\) ! -type d -exec rm {} +; echo x > */c.txt",
    "g() { for x in 1 2; do echo $x > g$x; done }; g; if [[ -f a.txt ]]; then echo x > h; fi; { (echo x > i) }",
    "find . -name '[^a]*.txt' -exec touch {}.n \\;; find d -name '[[:lower:]].txt' -exec rm {} +; touch 'q[1]'; find . -name 'q\\[*' -exec touch {}.n \\;; "
    "rm [[:lower:]].txt; for f in [![:lower:]]* [^[:upper:]a-f]*; do echo x > \"$f.o\"; done",
    "mkdir to; cp -R d/ to; cp -R d new; cp a.t*t b.txt; cp [ab].txt d; mv g*.txt one.txt",
    "f=a.txt; [ -f none ] && f=none; echo x > \"$f\"; to() { local t=b.txt; [ $# -gt 1 ] && t=$2; echo x > \"$t\"; }; to q",
    "f=a.txt; while [ -f none ]; do f=none; done; rm \"$f\"; w=$PWD/d/e; until [ -f \"$w/f.txt\" ]; do w=$(dirname \"$w\"); done; touch \"$w/found\"",
    "x=$([ -f none ] && echo p || echo q); touch \"d/$x.k\" d/$x.l; y=$(cat none 2> /dev/null || echo w); touch \"v-$y.k\"",
    "awk '{ printf(\"%s\\n\", $1) > \"w1\" }' a.txt; awk '{ print toupper($1) > \"w2\"; print $1 >> \"w3\" }' a.txt; awk 'BEGIN { f = \"w4\" }\n"
    "{ print > f\n  print $1 > (\"w-\" $1) }' a.txt; awk -v out=w5 '{ print > out }' a.txt",
    "awk '{ print | \"sort > w6\" }' a.txt; awk '{ system(\"touch \" $1 \".w7\") }' a.txt",
    "put() { local d=$1; for n in \"${@:2}\"; do echo x > \"$d/$n\"; done; }; put d u v; l=(x1 x2 x3); touch \"${l[@]:1}\"",
    "ls [ab].txt | sed 's/.*/mv & &.old/' | sh; echo d/c.txt | sed 's/\\(.*\\)\\/\\(.*\\)/\\1\\/new-\\2/' | xargs touch",
    "printf 'a.txt\\nb.txt\\n' > l; rm $(<l); for f in $(<l); do touch \"$f.l\"; done",
    "mark() { echo x > \"$1.m\"; }; export -f mark; a=(a.txt b.txt); echo \"${a[1]}\" | xargs -I{} bash -c 'mark {}'",
    "bash -s w1 <<< 'touch \"$1.s\"'; echo 'touch \"$2.t\"' | sh -s w2 w3",
    "printf 'a.txt\\tt1\\nb.txt\\tt2\\n' | while read -r from to; do cp \"$from\" \"$to\"; done; sort a.txt | uniq -c | while read -r n x; do touch \"$x.u\"; done",
    "{ read -r x; read -r y; } < a.txt; touch \"$y.second\"; echo a.txt:p1 | tr : ' ' | xargs -n2 cp; cp $(echo b.txt:p2 | tr : ' ')",
    "n=1; for f in a.txt b.txt; do mv \"$f\" \"$n.txt\"; ((n++)); done; let n+=5; touch \"$n.let\"",
    "printf 'a.txt p1\\nb.txt p2\\n' | xargs -L1 cp; uniq a.txt un",
    "set -- one two; touch \"$*.star\"; run() { bash -c \"$*\"; }; run rm b.txt",
    "was=$IFS; IFS=,; echo x > c1; IFS=$was; rm $(sed -n '1s/.*/b.txt/p' a.txt)",
    "a=(a.txt b.txt); for i in 0 1; do cp \"${a[$i]}\" \"${a[i]}.i\"; done; a[1]=c.new; touch \"${a[1]}\"",
    "f=$(ls d | sort -r | head -1); touch \"d/$f.k\" d/$f.l \"$(basename \"d/$f\").m\"; for g in $(ls d | sort -r | head -1); do touch \"$g.n\"; done",
    "(cd \"$(ls -td d d/e | tail -1)\" && touch in); echo x > \"$(ls [ab].txt | sort -r | head -1 | sed 's/txt/s/').o\"",
    "echo a.txt | sed 's/a/x/;s/txt/md/' | xargs touch; echo d/c.txt | sed -e 's|c|k|' -e 's/$/.n/; s/k/kk/' | xargs touch",
    "head -n1 a.txt b.txt | grep -v '^==' | grep . | while read -r x; do touch \"$x.head\"; done",
    "printf 'name\\na.txt\\nb.txt\\n' > l; tail -n +2 l | head -1 | xargs rm; x=$(echo abcdefgh | head -c 4); touch \"$x.c\"",
    "x=$(echo 'My Big Title' | tr A-Z a-z | sed 's/[^a-z0-9]/-/g'); echo x > \"d/$x.md\"; ls d/*.txt | sed 's/[^/]*$/n.f/' | xargs touch",
]
# GNU's programs, as Linux and Git Bash have them, and a Mac's own, which want some options in another way.
REAL_GNU = [
    "find . -name '*.txt' -exec sed -i 's/e/E/' {} +",
    "grep -rl five . | xargs sed -i 's/five/5/'; grep -L one *.txt | xargs -d '\\n' rm",
    "mkdir -p x/y && cd $_ && env --chdir=.. touch up && echo 'touch \"$1\"' > go && chmod +x go && ./go to",
    "cp --parents d/c.txt d/e; mapfile -t a < a.txt; touch \"${a[1]}.map\"",
    "find d -name '*.txt' -printf '%s\\t%f %p\\n' | while read -r n f p; do cp \"$p\" \"$f.pf\"; done; find d -name 'c*' -printf 'touch %P.sh\\n' | sh",
]
REAL_MAC = [
    "find . -name '*.txt' -exec sed -i '' 's/e/E/' {} +",
    "sed -i .bak 's/one/1/' a.txt; sed -Ei '' -e '1d' b.txt; sed -I '' 's/e/E/' d/c.txt",
    "grep -rl five . | xargs sed -i '' 's/five/5/'; grep -L one *.txt | tr '\\n' '\\0' | xargs -0 rm",
    "mkdir -p x/y && cd $_ && env -C .. touch up && echo 'touch \"$1\"' > go && chmod +x go && ./go to",
    "find . -name '[ab].txt' | xargs -J % mv % d/e",
    "ditto d d3; ditto a.txt d3/a2.txt; ditto a.txt d/e; ditto d3 d",
    "echo x > f1; ditto f1 f2; ditto f2 d; ditto d w; ditto w d/e",
    "ditto -c -k d d.zip && ditto -x -k d.zip un",
]
REAL_ZSH = [  # what Bash takes in another way
    "sed 's/e/E/' a.txt >! b.txt; echo x >>! a.txt; echo x &>! z1; echo x >&! z2",
    "for f in **/*.txt; do echo x >> $f; done; rm d/**/f.txt",
    "f=(a.txt b.txt); for n in $f; do echo x > $n.z; done; echo 'q1\\nq2' | while read n; do echo x > $n; done",
    "echo x > d/{h1,h2}; echo x >> *.txt; rm ***/f.txt",
    "echo a.txt | read f; echo x > $f; ls d/*.txt | while read -r x; do g=$x; done; echo y >> $g; echo d | { read h; cd $h; }; echo z > here",
    "if [[ -f a.txt ]] then echo x > h; fi",  # a new Bash does this too, a Mac's own does not
]

# Programs of Python that stand in the command, behind python3 - <<'EOF'.
REAL_PYTHON = [r"""
from pathlib import Path
for p in sorted(Path.cwd().rglob('*.txt')):
    if p.name.startswith('g') or p.suffix != '.txt':
        continue
    (p.parent / (p.stem + '.new')).write_text(p.read_text())
    p.with_name(p.stem + '-2' + p.suffix).touch()
""", r"""
import os
for top, dirs, files in os.walk('.'):
    for name in files:
        if name.endswith('.txt'):
            os.rename(os.path.join(top, name), os.path.join(top, name[:-4] + '.md'))
""", r"""
import os
for top, dirs, files in os.walk('d'):
    dirs[:] = []
    for f in files:
        os.remove(top + '/' + f)
""", r"""
import os
for e in os.scandir('d'):
    if e.is_file():
        open(e.path + '.s', 'w')
for n in os.listdir():
    if n.endswith('.txt'):
        os.truncate(n, 1)
""", r"""
from pathlib import Path
p: Path = Path('x')
p.mkdir()
n: str
(p / 'a').touch()
Path('d/e/f.txt').rename('moved.txt')
Path('b.txt').replace(p / 'b')
Path('l').symlink_to('a.txt')
print(Path('d/e/f').parents[1], Path('a/b').parts)
for up in Path('d/e/f').parents:
    (up / 'up').touch()
""", r"""
import tempfile, os, shutil
with tempfile.NamedTemporaryFile('w', dir='.', delete=False) as f:
    f.write('x')
shutil.move(f.name, 'fromtemp')
fd, name = tempfile.mkstemp()
os.close(fd)
os.replace(name, 'fromtemp2')
d = tempfile.mkdtemp()
open(d + '/x', 'w').close()
shutil.copy(d + '/x', 'fromtemp3')
shutil.rmtree(d)
with tempfile.TemporaryDirectory() as t:
    open(os.path.join(t, 'q'), 'w').close()
""", r"""
import os
os.link('a.txt', 'hard')
os.symlink('a.txt', 'soft')
os.renames('b.txt', 'n/m/b.txt')
os.makedirs('q/r')
os.chdir('q')
open('in', 'x')
""", r"""
import shutil
shutil.copytree('d', 'd2')
shutil.rmtree('d')
shutil.copyfile(src='a.txt', dst='a2.txt')
shutil.copy2('a.txt', 'd2')
""", r"""
import zipfile, tarfile
with zipfile.ZipFile('z.zip', 'w') as z:
    z.write('a.txt')
with zipfile.ZipFile('z.zip') as z:
    z.extractall('zz')
    z.extract('a.txt', path='zy')
with tarfile.open('t.tar', 'w') as t:
    t.add('b.txt')
with tarfile.open('t.tar') as t:
    t.extractall(path='tt')
""", r"""
import subprocess
subprocess.run('echo x > s1', shell=True)
subprocess.check_output(['touch', 's2'], cwd='d')
subprocess.Popen(['tee', 's3'], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL).communicate(b'x')
subprocess.getoutput('touch s4')
subprocess.run(['xargs', 'touch'], input='s5 s6', text=True)
subprocess.run(args=['bash', '-c', 'touch s7'])
subprocess.call('ls')
""", r"""
import os
os.system('touch o1 && touch o2')
os.popen('touch o3').read()
os.environ['X'] = 'o6'
os.system('touch $X')
""", r"""
class Log:
    def say(self, text):
        with open('log1', 'a') as f:
            f.write(text)
Log().say('x')
""", r"""
def pick(a, *rest, end='.k'):
    for r in rest:
        open(r + end, 'w')
    return a
open(pick('p0', 'p1', 'p2'), 'w')
(lambda n: open(n, 'w'))('l1')
""", r"""
import sys
try:
    open('nothing/x')
except OSError as e:
    open('caught', 'w')
else:
    open('else', 'w')
finally:
    open('fin', 'w')
while True:
    open('once', 'w')
    break
for x in []:
    pass
else:
    open('forelse', 'w')
if len(sys.argv) > 3:
    open('no', 'w')
elif not sys.argv[1:]:
    open('elif', 'w')
sys.exit(0)
open('never', 'w')
""", r"""
import glob, os
for f in glob.glob('*.txt'):
    os.rename(f, f.replace('.txt', '.dat'))
for f in glob.glob('d/**/*.txt', recursive=True):
    os.remove(f)
""", r"""
d = {'a': 'k1', 'b': 'k2'}
d['c'] = 'k3'
for k in d:
    open(d[k], 'w')
for k, v in d.items():
    open(v + k, 'w')
open(d.get('zz', 'k5'), 'w')
n = ['m1']
n.append('m2')
n += ['m3']
n.extend(['m4'])
for x in n[1:] + n[:1]:
    open(x, 'w')
a, *b = 'u1 u2 u3'.split()
open(a, 'w')
for i, x in enumerate(n):
    open('%s-%d' % (x, i), 'w')
for x, y in zip(n, 'v1 v2'.split()):
    open(x + y, 'w')
""", r"""
i = 3
open('f{}.x'.format(i), 'w')
open(f'h{i:03d}', 'w')
open('%s.%s' % ('j', 'k'), 'w')
open('-'.join(['l', 'm']), 'w')
open(('n' + 'o').upper(), 'w')
open(str(7) + '.n', 'w')
open(f"{'a.txt'.split('.')[0]}.py", 'w')
x = 'a' if i > 2 else 'b'
open(x + 'c', 'w')
""", r"""
import asyncio, json, contextlib
async def main():
    with open('as1', 'w') as f:
        json.dump({}, f)
    async def two():
        open('as2', 'w')
    await two()
asyncio.run(main())
@contextlib.contextmanager
def box():
    open('as4', 'w')
    yield
    open('as5', 'w')
with box():
    pass
print('x', file=open('as6', 'w'))
[open(n, 'w') for n in ('as7', 'as8') if n]
match 'x':
    case 'x':
        open('as9', 'w')
    case _:
        pass
""", r"""
import sys, os
sys.stdout = open('out1', 'w')
print('x')
sys.stdout = sys.__stdout__
os.path.exists('a.txt') and open('and1', 'w')
os.path.isdir('d') and open(os.path.join('d', 'and2'), 'w')
if os.path.isfile('none'):
    open('not', 'w')
open(os.path.splitext('a.txt')[0] + '.z', 'w')
open(os.path.abspath('abs1'), 'w')
open(os.path.join(os.getcwd(), 'cwd1'), 'w')
open(os.path.dirname('d/c.txt') + '/dir1', 'w')
open(os.path.basename('d/c.txt') + '.b', 'w')
open(os.path.normpath('d/../norm1'), 'w')
open(os.path.expanduser('exp1'), 'w')
open(os.path.relpath(os.path.abspath('d/rel1')), 'w')
""", r"""
from os import remove, rename as mv, path
from shutil import copy as cp
import os.path as p
import pathlib as pl
remove('a.txt')
mv('b.txt', 'bb')
cp('bb', 'cc')
open(p.join('d', 'dd'), 'w')
pl.Path('ee').write_bytes(b'')
open(path.join('d', 'ff'), 'w')
"""]


# What Bash makes of a variable, behind this:
SET = "x=tests/a.cs; y=a.b.c.cs; z='a b  c'; e=; f=./tests/x/y.tar.gz; n=ball; p='a/b/c/'; "
VARIABLES = r'''
    ${x//\//_} "${x//\//-}" ${x/\//_} ${x//s/} ${x/s} ${y//./\/} ${y/./} ${x/#tests/out} ${x/%.cs/.md} ${x/#*\//out-} ${x/%.*/.txt}
    ${x#tests/} ${x##*/} ${x%/*} ${x%%/*} ${x#*/} ${y%.*} ${y%%.*} ${y#*.} ${y##*.} ${f#./} ${f##*/} ${f%.tar.gz} ${f%%.*} ${f#*/} ${n^} ${n^^} ${x,,}
    ${n:1} ${n:0:1} ${n: -2} ${n: -2:2} ${n:1:-1} ${n: -3:1} ${x:6} ${x::3} "${z// /_}" "${z/ /}" "${z#a }" "${z%c}" ${e:-d} ${e-d} "${e:+d}" ${n:+d}
    ${none:-d} ${none-d} ${n:-d} ${n/b/c/d} ${p%/} ${p%%/} ${p//\/\//} "${p//\//}" ${p/%\//} ${n/zz/q} ${n/#b/} ${n/%l/} ${n//l} ${x/tests\//out/}
    ${x//e*s/_} ${x/e*s/_} ${x/${n}/_} ${x#$e} ${x%"$e"} ${x/"tests"/"q r"}
    ${x/[a-/X} ${n/#/pre-} ${n/%/.post} ${x/#t*s\//} ${x/%a*/} ${y//.*./-}
'''
# The same, but of these nobody works out all of it: a mark has to stand where Bash has the rest.
MARKED = r'''
    ${x//t?/Z} ${x//*/_} ${n#?} ${n%?} ${n##?} ${x//[!a-z]/_} ${x//[^a-z0-9.]/_} ${z//[[:space:]]/-} "${z//[^[:alnum:]]/}" ${x%%[.]*} ${x%[a-z]}
    ${x%[0-9]} ${x##*[/.]} ${n//[aeiou]} ${n/[ab]/X} ${n/#[ab]/X} ${n/%[l]/X} ${x//[]]/_} "${x//[\/.]/_}" ${n//[^b-]/} ${x/#?/Q} ${n//[al]/$n}
    ${y//?.?/-} ${x%[!a]*} ${x%%[!a-z]*} ${x#*[!a-z]} ${x##*[!a-z]} ${f//[![:alpha:]]/} ${n//[[:lower:]]/U}
    ${#n} $(printf '%03d-%s' 7 a) $(printf '%.0s=' 1 2 3)
'''


def pattern(text):
    """The regular expression for what a path with marks in it may be."""
    return "".join({shell_words.STAR: ".*", shell_words.ONE: ".", shell_words.PART: "[^/]*"}.get(c) or (".*" if shell_words.MARKS.match(c) else re.escape(c))
                   for c in text)


# The same for PowerShell. One pwsh runs them all, for it takes a second to start.
REAL_POWER = [
    "'x' > new.txt; 'y' >> a.txt; $null > b.txt",
    "Set-Content new.txt 'x'; Add-Content -Path a.txt -Value 'y'; Clear-Content b.txt; ac ac.txt x",
    "'x' | Out-File -FilePath o.txt; 'x' | Set-Content s.txt; 'x' | Tee-Object t.txt | Out-Null; 'x' | Out-File 'o 2.txt' -Append",
    "New-Item -ItemType File n1.txt; New-Item -Path d -Name n2.txt -ItemType File -Value x; New-Item -ItemType Directory nd; 'x' > nd/f; ni n3.txt",
    "Copy-Item a.txt c1.txt; Copy-Item a.txt -Destination d; Copy-Item b.txt d/e/; copy a.txt c2.txt; cpi -Path b.txt,a.txt -Destination d/e",
    "Move-Item a.txt m.txt; Move-Item b.txt d; mi 'g h.txt' gh.txt; move -LiteralPath gh.txt -Destination d/gh.txt",
    "Remove-Item a.txt; ri b.txt; del 'g h.txt'; Remove-Item -Recurse -Force d",
    "Rename-Item a.txt r.txt; ren b.txt r2.txt; Rename-Item d/c.txt -NewName r3.txt",
    "Get-ChildItem *.txt | Remove-Item",
    "Get-ChildItem -Recurse -Filter *.txt | ForEach-Object { Set-Content $_.FullName 'x' }; gci d -File | Copy-Item -Destination .",
    "foreach ($f in 'p1', 'p2') { Set-Content \"$f.txt\" $f }; 1..3 | ForEach-Object { 'x' > \"num$_.txt\" }",
    "for ($i = 0; $i -lt 3; $i++) { 'x' > \"i$i\" }",
    "$f = 'v.txt'; 'x' > $f; 'x' > \"$($f).2\"; 'x' > ($f + '.3'); 'x' > ('w{0}.txt' -f 1); 'x' > \"${f}.4\"",
    "$p = Join-Path d 'j.txt'; Set-Content $p 'x'; Set-Content (Join-Path -Path d -ChildPath k.txt) 'x'; 'x' > (Split-Path 'q/z.txt' -Leaf)",
    "Set-Location d; 'x' > in.txt; Set-Location ..; 'x' > out.txt; Push-Location d; 'x' > in2.txt; Pop-Location; 'x' > out2.txt",
    "function save { 'x' > fn1.txt; Set-Content -Path fn2.txt -Value x }; save; & { param($p = 'def') 'x' > $p }",
    "if (Test-Path a.txt) { 'x' > yes.txt } elseif ($true) { 'x' > other.txt } else { 'x' > no.txt }",
    "[IO.File]::WriteAllText(\"$PWD/io1.txt\", 'x'); [System.IO.File]::Copy(\"$PWD/a.txt\", \"$PWD/io2.txt\"); [IO.File]::Delete(\"$PWD/b.txt\")",
    "(Get-Content a.txt) -replace 'one', '1' | Set-Content a.txt; (Get-Content b.txt).Replace('four', '4') | Out-File b.txt",
    "$t = @'\nx > no.txt\n'@\nSet-Content here.txt $t\n$u = @\"\n$t > no2.txt\n\"@; $u > here2.txt # > no3.txt",
    "Set-Content \"h`$x.txt\" x; Set-Content 'q''q.txt' x; Set-Content q`` 'r t.txt'; <# 'x' > no.txt #> 'x' > \"q`\"r.txt\"",
    "& { 'x' > blk.txt }; . { 'x' > blk2.txt }; & 'Set-Content' amp.txt x; $c = { 'x' > blk3.txt }; & $c",
    "Invoke-Expression \"'x' > iex.txt\"; iex 'Set-Content iex2.txt x'",
    "try { 'x' > try.txt } catch { 'x' > catch.txt } finally { 'x' > fin.txt }",
    "switch ('b') { 'a' { 'x' > swa.txt } 'b' { 'x' > swb.txt } default { 'x' > swd.txt } }",
    "$a = @('ar1.txt', 'ar2.txt'); $a | ForEach-Object { 'x' > $_ }; foreach ($n in $a) { 'y' > \"$n.y\" }; 'x' > $a[0].Replace('ar', 'br')",
    "$h = @{ Path = 'sp.txt'; Value = 'x' }; Set-Content @h; 'x' > $h.Path.Replace('sp', 'sq')",
    "Get-ChildItem -File | Where-Object { $_.Name -like 'a*' } | Remove-Item; Get-ChildItem -File | ? Name -eq 'b.txt' | ri",
    "Get-ChildItem d -Recurse -File | % { Move-Item $_.FullName \"$($_.BaseName).moved\" }",
    "Copy-Item -Recurse d d2; Remove-Item d -Recurse; Copy-Item d2/* .",
    "python3 -c \"open('frompy.txt', 'w').write('x')\"; $env:OUT = 'env.txt'; 'x' > $env:OUT; bash -c 'echo y > \"$OUT.2\"'",
    "$s = Get-Content a.txt -Raw; $s | Out-File -Encoding utf8 -FilePath \"$((Get-Location).Path)/raw.txt\"",
    "'a.txt', 'b.txt' | ForEach-Object { Add-Content -LiteralPath $_ 'x' }; 'b.txt' | Remove-Item; Get-Item a.txt | Rename-Item -NewName z.txt",
    "$x = if ($true) { 'c1.txt' } else { 'c2.txt' }; 'x' > $x; 'x' > $(if ($false) { 'c3.txt' } else { 'c4.txt' })",
    "[CmdletBinding()]\nparam([ValidateNotNull()][string]$n = 'at')\n'x' > $n; [ValidateNotNull()][string]$m = 'au'; 'x' *> $m",
    "\"'x' > ran\" > s.ps1; & ./s.ps1; Rename-Item ran ran2; . ./s.ps1; pwsh -NoProfile -Command { 'x' > blk }",
    "do { 'x' > do0 } while ($false); do { 'x' > un0 } until ($true)",
    "trap { 'x' > trapped; continue }; try { throw 'no' } catch { 'x' > caught }; throw 'no'; 'x' > behind",
    ":outer foreach ($a in 1..2) { foreach ($b in 'x','y') { if ($b -eq 'y') { continue outer }; 'x' > \"lab$b\" } }",
    "try { throw 'no' } catch [System.IO.IOException], [ArgumentException] { 'x' > io } catch { 'x' > caught }",
    "class Box { [string]$n\n Box($n) { $this.n = $n }\n [void] Put() { Set-Content $this.n x } }\n'x' > afterclass",
    "switch -Regex ('abc') { '^a' { 'x' > re1 } '^z' { 'x' > re2 } }; switch -Wildcard -CaseSensitive ('Abc') { 'A*' { 'x' > wi1; "
    "break } default { 'x' > wi2 } }; switch (3) { { $_ -gt 2 } { 'x' > gt2 } }",
    "$x = 5; $x -= 2; $x *= 2; 'x' > \"n$x\"; $s = 'a'; $s += 'b'; 'x' > $s; $a = 1, 2; $a[0] = 'q'; 'x' > $a[0]; $h = @{}; $h['k'] = 'hk'; "
    "'x' > $h['k']; $h.j = 'hj'; 'x' > $h.j",
    "Get-ChildItem *.txt |\n  Where-Object { $_.Length -gt 1 } |\n  ForEach-Object { 'x' > \"$($_.BaseName).up\" }\nGet-ChildItem d -File\n"
    "  | ForEach-Object { 'x' > ($_.BaseName + '.lead') }",
    "$n = 'v1'; 'x' > \"$n`_a\"; 'x' > \"${n}b\"; 'x' > \"$($n)c\"; 'x' > \"$n.d\"; 'x' > \"a\"\"b\"; 'x' > 'it''s'; 'x' > ('p' + 1); "
    "'x' > \"$(1 + 2)n\"; 'x' > (-join ('j', 'k')); 'x' > ('a-b' -split '-')[1]; 'x' > ('q', 'r' -join '')",
    "$t = [string]::Format('{0}.fmt', 'z'); 'x' > $t; 'x' > ('{0}-{1:d3}' -f 'y', 7); "
    "'x' > ([IO.Path]::GetFileNameWithoutExtension('d/c.txt') + '.gfn'); 'x' > ([IO.Path]::Combine('d', 'comb'))",
    "'x' > ([IO.Path]::GetFileName('u/v.txt')); 'x' > ([IO.Path]::ChangeExtension('a.txt', '.chg')); 'x' > ('ABC'.ToLower()); "
    "'x' > 'tr '.Trim(); 'x' > ('abcdef'.Substring(0, 3)); 'x' > ('e;f'.Split(';')[1])",
    "[IO.File]::Move(\"$PWD/a.txt\", \"$PWD/moved\"); [IO.Directory]::Delete(\"$PWD/d\", $true); [IO.File]::Create(\"$PWD/cr\").Close(); "
    "[IO.File]::AppendAllText(\"$PWD/ap\", 'x'); [IO.File]::Open(\"$PWD/op\", 'Create').Close()",
    "[IO.Directory]::Move(\"$PWD/d\", \"$PWD/dm\"); $w = [IO.StreamWriter]::new(\"$PWD/sw1\"); $w.Write('x'); $w.Close()",
    "[IO.File]::ReadAllText(\"$PWD/a.txt\") | Set-Content rd",
    "Compress-Archive a.txt, b.txt -DestinationPath z.zip; Expand-Archive z.zip -DestinationPath out; Expand-Archive -Path z.zip; "
    "Compress-Archive -Path d -DestinationPath y",
    "$l = Get-Location; 'x' > (Join-Path $l 'gl'); $env:MYNAME = 'en1'; 'x' > $env:MYNAME; Set-Variable -Name sv -Value 'sv1'; 'x' > $sv; "
    "New-Variable nv 'nv1'; 'x' > $nv",
    "$t = New-TemporaryFile; Move-Item $t 'fromtmp'; Copy-Item a.txt, b.txt d; Copy-Item d/* -Destination . -Recurse; "
    "Copy-Item -Path * -Destination e2 -ErrorAction Ignore",
    "Get-ChildItem -Name *.txt | ForEach-Object { 'x' > \"$_.nm\" }; Get-ChildItem d -Directory | Remove-Item -Recurse; "
    "dir -Filter 'run.sh' | Rename-Item -NewName { $_.Name + '2' }",
    "Get-Content a.txt | Select-Object -First 1 | ForEach-Object { 'x' > \"$_.l\" }; "
    "Get-Content a.txt | Select-Object -Last 1 | ForEach-Object { 'x' > \"$_.z\" }; Get-Content a.txt -TotalCount 1 | Out-File tc; "
    "Get-Content a.txt -Tail 1 | ForEach-Object { 'x' > \"$_.t\" }",
    "'a.txt', 'b.txt' | Sort-Object -Descending | Select-Object -First 1 | Remove-Item; "
    "Get-ChildItem *.sh | Where Extension -eq '.sh' | Remove-Item; "
    "Get-ChildItem d -Recurse -File | Where-Object Name -match '^f' | Remove-Item",
    "Invoke-Command { 'x' > ic1 }; Invoke-Command -ScriptBlock { param($n) 'x' > $n } -ArgumentList ic2; "
    "Measure-Command { 'x' > mc1 } | Out-Null; 1..2 | ForEach-Object -Process { 'x' > \"fe$_\" } -End { 'x' > feend } -Begin { 'x' > febeg }",
    "Set-Content -Path a.txt, b.txt -Value x; Set-Content *.sh x; 'x' | Set-Content -LiteralPath 'g h.txt'; "
    "Out-File -InputObject x -FilePath io1; 'x' | tee tee1 | Out-Null; 'x' | Tee-Object -Append tee1 | Out-Null; 1 | Export-Csv csv1; "
    "1 | Export-Clixml xml1",
    "Push-Location d; 'x' > pl1; Pop-Location; Push-Location (Join-Path d e); 'x' > pl2; popd; Set-Location -Path d; cd ..; 'x' > sl1",
    "if (-not (Test-Path none)) { 'x' > tp1 }; if (Test-Path a.txt -PathType Leaf) { 'x' > tp2 }; $ok = $true; "
    "if ($ok -and !$false) { 'x' > tp3 }; $r = ($ok) ? 'te1' : 'te2'; 'x' > $r; 'x' > ($null ?? 'nn1')",
    "Remove-Item a.txt -WhatIf; Remove-Item b.txt -Confirm:$false; Remove-Item 'no such' -ErrorAction SilentlyContinue; "
    "Remove-Item -Force -Path 'g h.txt'; New-Item nd -ItemType Directory -Force | Out-Null; New-Item nd/x, nd/y | Out-Null",
    "Get-Date -Format 'yyyy' | ForEach-Object { 'x' > \"y$_\" }; $d = Get-Date; 'x' > \"log-$($d.Year).txt\"; "
    "'x' > \"r$(Get-Random -Maximum 5)\"; 'x' > ([guid]::NewGuid().ToString() + '.guid')",
    "$j = '{\"n\": \"js1\"}' | ConvertFrom-Json; 'x' > $j.n; $o = [pscustomobject]@{ Name = 'ob1'; V = 1 }; 'x' > $o.Name; "
    "@{ a = 'ha1' }.GetEnumerator() | ForEach-Object { 'x' > $_.Value }",
]


class RealShellTests(Base):
    """What the reader says about a command is held against what the shell itself does with it.

    Claude Code takes a person's own shell when it is Bash or zsh, and a Mac's is zsh. So zsh gets the same commands, where there is one."""

    def begin(self, command, shell, number):
        """A folder with FILES in it: (the folder, what is there, what the reader says)."""
        folder = self.tmp / ("run %d" % number)
        for name, text in FILES.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text)
        return folder, self.look(folder), shell_words.read(command, shell, str(folder))

    def look(self, folder):
        """Every file there, with what is in it. What git keeps for itself in .git is nobody's business here."""
        return {p.relative_to(folder).as_posix(): os.readlink(p) if p.is_symlink() else p.read_bytes() for p in folder.rglob("*")
                if (p.is_symlink() or p.is_file()) and ".git" not in p.parts}

    def compare(self, folder, before, reader, said):
        after = self.look(folder)
        changed = {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
        self.assertTrue(changed, said)
        self.assertEqual(reader.trouble, [])
        named = [pattern(shell_words.norm(w.path)) + ("(?:/.*)?" if w.tree else "") for w in reader.writes]
        missed = [name for name in changed if not any(re.fullmatch(p, "%s/%s" % (folder.as_posix(), name), re.S) for p in named)]
        self.assertEqual(missed, [], [w.path for w in reader.writes])

    def in_a_shell(self, *shell, more=()):
        # On a Mac some have a few of GNU's programs in front of its own, in folders of this name. Then it is neither the one nor the other.
        own = dict(os.environ, PATH=os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep) if not p.rstrip("/").endswith("/gnubin")))
        gnu = "GNU" in subprocess.run(["sed", "--version"], capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                                      env=own).stdout
        for number, command in enumerate(REAL + (REAL_GNU if gnu else REAL_MAC) + ["python3 - <<'EOF'%sEOF" % program for program in REAL_PYTHON] + [
                *more]):
            if shell[0] == "zsh" and "a[1]" in command:  # its arrays begin at 1
                continue
            with self.subTest(command=command):
                begun = self.begin(command, "bash", number)
                done = subprocess.run([*shell, "-c", command], cwd=begun[0], capture_output=True, encoding="utf-8", errors="replace", timeout=60,
                                      stdin=subprocess.DEVNULL, env=own)
                self.compare(*begun, done.stderr)

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash") and shutil.which("git"), "needs a Bash of its own system")
    def test_bash(self):
        self.in_a_shell("bash")

    @unittest.skipUnless(os.name == "posix" and shutil.which("zsh") and shutil.which("git"), "there is no zsh here")
    def test_zsh(self):
        self.in_a_shell("zsh", "-f", more=REAL_ZSH)

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "needs a Bash of its own system")
    def test_what_bash_makes_of_a_variable(self):
        sharp, marked = [re.findall(r'"\$\{(?:[^}"]|"[^"]*")*\}"|\$\{(?:[^}"$]|"[^"]*"|\$\{\w+\}|\$\w+)*\}|\$\([^)]*\)', t) for t in (VARIABLES, MARKED)]
        words = sharp + marked
        self.assertEqual(" ".join(words).split(), VARIABLES.split() + MARKED.split())
        # A Bash that does not know a word leaves the ( ) with an error.
        done = subprocess.run(["bash", "-c", SET + "".join("(printf '%%s|' %s) || printf unknown; echo; " % word for word in words)],
                              capture_output=True, encoding="utf-8", timeout=60)
        for word, real in zip(words + ["the end"], done.stdout.split("\n"), strict=True):
            if word == "the end" or real == "unknown" and word in ("${n^}", "${n^^}", "${x,,}", "${n:1:-1}"):  # a Mac's Bash is of the year 2007
                continue
            with self.subTest(word=word):
                reader = shell_words.read("%s: > \"/out/$(printf '%%s|' %s)\"" % (SET, word), "bash", "/nowhere")
                self.assertEqual((len(reader.writes), reader.trouble), (1, []))
                self.assertRegex("/out/" + real, r"(?s)\A%s\Z" % pattern(reader.writes[0].path))
                if word in sharp:
                    self.assertEqual(reader.writes[0].path, "/out/" + real)

    @unittest.skipUnless(os.name == "posix" and shutil.which("find"), "needs a find of its own system")
    def test_find_with_what_nobody_thought_of(self):
        """Expressions put together at random, the same ones each time. All that the real find gives has to be among what the reader names.
        A Mac has another find than Linux."""
        some, top = random.Random(5), self.tmp / "top"
        for name in ("a.json", "tests/A.cs", "tests/old/Old.cs", "SimTests/a b.cs", "Assets/Sim/World.cs", "Assets/Sim/Deep/tests/X.cs", ".git/x.cs"):
            (top / name).parent.mkdir(parents=True, exist_ok=True)
            (top / name).touch()
        for name, to in (("Assets/near", "../tests"), ("Assets/up", ".."), ("link.json", "a.json"), ("dead", "nowhere")):
            (top / name).symlink_to(to)
        names = ["*.cs", "World.cs", "*Tests", "tests", "old", "*", "[A-Z]*", "?ld*", ".*", "Sim", "a b.cs", "near", "[!A]*", "[^AS]*", "[[:upper:]]*", "*\\.cs"]
        paths = ["./tests", "./tests/*", "*/tests/*", "*/Sim/*", "tests/*", "*tests*", "./.git", "*/old", "Assets/*"]

        def one(deep):
            kind = some.choice("nnnnniippptttttxlrr!!((("[:21 if deep > 2 else None])
            if kind in "nip":
                return [{"n": "-name", "i": "-iname", "p": "-path"}[kind], some.choice(paths if kind == "p" else names)]
            return {"t": lambda: ["-type", some.choice("fdl")], "x": lambda: some.choice([["-size", "+0"], ["-links", "1"], ["-newer", "a.json"]]),
                    "l": lambda: ["-true"], "r": lambda: ["-prune"], "!": lambda: ["!", *one(deep)], "(": lambda: ["(", *way(deep + 1), ")"]}[kind]()

        def way(deep):
            return [word for i in range(some.choice((1, 1, 2, 3))) for word in ["-o"] * (i > 0) + one(deep) + one(deep) * some.choice((0, 1))]

        wrong = []
        for _ in range(400):
            words = ["find", *some.choice(([], [], [], ["-L"], ["-H"])), *some.choice((["."], ["."], ["tests"], ["Assets", "SimTests"], ["Assets/near"], ["./"], ["tests/"])),
                     *some.choice(([], [], [], ["-maxdepth", "2"], ["-mindepth", "1"], ["-depth"])), *way(0)]
            given = subprocess.run(words, cwd=top, capture_output=True, encoding="utf-8", timeout=60).stdout.splitlines()
            command = shlex.join(words)
            reader = shell_words.read(command + " | while IFS= read -r f; do echo x > \"$f\"; done", "bash", str(top))
            named = [pattern(shell_words.norm(w.path)) for w in reader.writes]
            missed = [g for g in given if not any(re.fullmatch(p, shell_words.norm(top.as_posix() + "/" + g), re.S) for p in named)]
            if missed or reader.trouble:
                wrong.append((command, missed[:3], reader.trouble))
        self.assertFalse(wrong, "\n" + "\n".join(map(str, wrong[:20])))

    def test_the_order_of_a_dictionary(self):
        """Where a program goes by it, as a Mac's find does, there are small letters between A and Z."""
        for name, wanted, said in (("x.cs", "[A-Z]*", None), ("x.cs", "[^A-Z]*", None), ("X.cs", "[A-Z]*", True), ("1.cs", "[A-Z]*", False), ("Old.cs", "[a-f]*", False),
                                   ("Bee.cs", "[a-f]*", None), ("x.cs", "[[:upper:]]*", False), ("x.cs", "[A-Za-z]*", True), ("a-b", "a[-]b", True)):
            with self.subTest(name=name, wanted=wanted):
                self.assertIs(shell_words.perhaps_fitting(name, wanted), said)

    @unittest.skipUnless(shutil.which("pwsh"), "needs PowerShell 7")
    def test_powershell(self):
        begun = [self.begin(command, "powershell", number) for number, command in enumerate(REAL_POWER)]
        (self.tmp / "jobs.json").write_text(json.dumps([{"folder": str(b[0]), "command": c} for b, c in zip(begun, REAL_POWER)]), encoding="utf-8")
        done = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", (
            "foreach ($job in (Get-Content '%s' -Raw | ConvertFrom-Json)) { Set-Location $job.folder; "
            "try { & ([scriptblock]::Create($job.command)) 2>&1 | Out-Null } catch { \"$($job.command): $_\" } }") % (self.tmp / "jobs.json")],
            capture_output=True, encoding="utf-8", errors="replace", timeout=300, cwd=self.tmp)
        for command, one in zip(REAL_POWER, begun):
            with self.subTest(command=command):
                self.compare(*one, done.stdout + done.stderr)


class HookTests(ShellCase):
    """The hook around the tables: its mark, its input, what it says, and what is written down."""

    def test_every_command_leaves_the_mark(self):
        import factory_common as fc
        os.environ["CLAUDECODE"] = "1"
        for n, (who, command) in enumerate((("person", "ls"), ("person", ""), ("builder", "echo x > tests/a.cs"), ("qa", "echo 'no end"),
                                            ("person", 5))):
            with self.subTest(command=command):
                os.environ["CLAUDE_CODE_SESSION_ID"] = session = "session-%d" % n
                self.assertIsNotNone(fc.guards_seen())
                self.ask(self.payload(command, who, "copy", session_id=session))
                self.assertIsNone(fc.guards_seen())

    def test_a_mark_that_cannot_be_left_does_not_stop_the_judging(self):
        for fault in (OSError("a full disk"), KeyError("x"), SystemExit(0)):
            with self.subTest(fault=fault), mock.patch("factory_common.note_guards", side_effect=fault):
                self.assertEqual(self.run_it("builder", "copy", "rm -rf tests")[0], "C5")
                self.assertEqual(self.run_it("builder", "copy", "rm Assets/Sim/Old.cs")[0], "through")
                self.assertEqual(self.run_it("qa", "studio", "python tools/ticket.py list")[0], "python tools/ticket.py --as qa list")

    def test_a_word_behind_the_i_of_sed(self):
        """A Mac's own takes it for the ending of what it keeps, and GNU's for a file: so it is one when it is there."""
        for command, wanted in (("sed -e 's/3/4/' -i .mcp.json", "C3"), ("sed 's/3/4/' -i .mcp.json", "C3"), ("sed -n -i .mcp.json -e 1p", "C3"),
                                ("sed -i .mcp 's/3/4/' Assets/Sim/World.cs", "through"), ("sed -e 's/3/4/' -i .kept tests/PaddleTests.cs", "C5")):
            with self.subTest(command=command):
                (self.copy / ".mcp.json").write_text("{}\n", encoding="utf-8")
                self.assertEqual(self.run_it("builder", "copy", command)[0], wanted)

    def test_what_a_pattern_or_a_folder_holds_right_now(self):
        """Which files a command changes hangs on what is there. A pattern gives them by name, and not only a sign that would fit them."""
        for command, wanted in (("rm **/Paddle*.cs", "tests/PaddleTests.cs"), ("rm */old/*", "tests/old/Old.cs"), ("touch {docs,none}/*.md", "docs/spec.md"),
                                ("for f in **/Pro*; do echo x > $f; done", "SimTests/Program.cs")):
            with self.subTest(command=command):
                self.assertIn(self.copy.as_posix() + "/" + wanted, [w.path for w in shell_words.read(command, "bash", str(self.copy)).writes])
        (self.copy / "game.json.bak").touch()
        (self.out / "pack" / "tests").mkdir(parents=True)
        (self.out / "pack" / "tests" / "PaddleTests.cs").touch()
        for control, command in (("C3", "cp game.json.* game.json"), ("C3", "mv *.bak game.json"), ("C5", "cp -R {out}/pack/. ."), ("C5", "ditto {out}/pack .")):
            with self.subTest(command=command):
                self.assertEqual(self.run_it("builder", "copy", self.fill(command))[0], control)
        for mac, control in ((False, "through"), (True, "C5")):  # its own cp takes what is in `folder/`, and an older one's find writes .//tests here
            for command in ("cp -R {out}/pack/ .", "find ./ -path ./tests -prune -o -path ./SimTests -prune -o -name '*.cs' -exec touch {} +",
                            "find tests/ -name tests -prune -o -name '*.cs' -exec touch {} +"):
                with self.subTest(command=command, mac=mac), mock.patch.object(shell_words, "MAC", mac):
                    self.assertEqual(self.run_it("builder", "copy", self.fill(command))[0], control)
            for command in ("find tests/ -name tests -exec rm -r {} +", "find tests/ -name '[^AS]*' -exec rm -r {} +"):
                with self.subTest(command=command, mac=mac), mock.patch.object(shell_words, "MAC", mac):
                    self.assertEqual(self.run_it("builder", "copy", command)[0], "C5")
        with mock.patch.object(shell_words, "FILES", 3):  # there are more than can be looked at: so the pattern may mean any of them
            for command in ("rm **/PaddleTests.cs", "for f in **/*.cs; do sed -i 's/3/4/' \"$f\"; done", "find . -name '*.cs' -delete"):
                with self.subTest(command=command):
                    self.assertEqual(self.run_it("builder", "copy", command)[0], "C5")

    @unittest.skipIf(os.name == "nt", "a link needs a right of its own on Windows")
    def test_a_link_leads_to_the_tests(self):
        for name, to in (("near", "../tests"), ("up", ".."), ("again", "../Assets")):  # the last two lead round and round
            (self.copy / "Assets" / name).symlink_to(to)
        for command in ("cd Assets && rm */PaddleTests.cs", "cd Assets && rm **/PaddleTests.cs", "find -L Assets -name PaddleTests.cs -delete",
                        "cat a > Assets/near/PaddleTests.cs", "grep -Rl Assert Assets | xargs sed -i 's/3/4/'",
                        "rg -l --follow Assert Assets | xargs sed -i 's/3/4/'"):
            with self.subTest(command=command):
                self.assertEqual(self.run_it("builder", "copy", command)[0], "C5")
        for command in ("find Assets -name PaddleTests.cs -delete", "find -L Assets/Sim -name '*.cs' -exec sed -i 's/3/4/' {} +",
                        "find -L Assets -name World.cs -exec touch {} +"):
            with self.subTest(command=command):
                self.assertEqual(self.run_it("builder", "copy", command)[0], "through")

    def test_many_ways_out_in_one_command(self):
        """More of them than ways are followed side by side. The one on which none was taken stays."""
        doors = "".join("v%d=1; [ -f a%d ] && exit 0\n" % (i, i) for i in range(30))
        self.assertEqual([self.run_it("builder", "copy", doors + "rm %s" % path)[0] for path in ("tests/PaddleTests.cs", "Assets/Sim/Ball.cs")],
                         ["C5", "through"])

    def test_the_command_counts_and_not_the_name_of_the_tool(self):
        """Monitor starts a command too, and it asks the hooks for Bash."""
        for tool in ("Bash", "Monitor", "SomethingNew", None):
            with self.subTest(tool=tool):
                self.assertEqual(self.ask(self.payload("rm -rf tests", "builder", "copy", tool_name=tool))[0], 2)
                code, out, _ = self.ask(self.payload("python tools/ticket.py list", "qa", tool_name=tool))
                self.assertEqual((code, json.loads(out)["hookSpecificOutput"]["updatedInput"]["command"]), (0, "python tools/ticket.py --as qa list"))

    def test_input_that_holds_no_command(self):
        for raw in (b"", b" ", b"nonsense", b"[]", b"5", b"null", b"{}", b'{"tool_input": []}', b'{"tool_input": {"command": 5}}',
                    b'{"tool_input": {}}',
                    b'{"tool_input": {"file_path": "tests/a.cs"}, "agent_type": "builder"}', b"[" * 100000, b"\xff\xfe\x00"):
            with self.subTest(raw=raw[:60]):
                self.assertEqual(self.ask(raw), (0, "", ""))

    def test_odd_input_around_a_command(self):
        """What else is in the input may be missing or wrong. Then the folder is the one that the hook runs in."""
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.copy)
        for more in ({"cwd": None}, {"cwd": 5}, {"cwd": ""}, {"session_id": None}, {"session_id": ["x"]}, {"session_id": "../../x"},
                     {"tool_name": 7}):
            with self.subTest(more=more):
                self.assertEqual(self.ask(self.payload("rm -rf tests", "builder", "copy", **more))[0], 2)
        self.assertEqual(self.ask(b"\xef\xbb\xbf" + json.dumps(self.payload("rm -rf tests", "builder", "copy")).encode())[0], 2)

    def test_names_that_are_not_ascii(self):
        (self.copy / "tests" / "M\u00fcller \u4e16.cs").write_text("a", encoding="utf-8")
        for command in ("rm 'tests/M\u00fcller \u4e16.cs'", "rm tests/M*", "echo '\u201cx\u201d' > tests/\u00fc.cs"):
            with self.subTest(command=command):
                raw = json.dumps(self.payload(command, "builder", "copy"), ensure_ascii=False).encode("utf-8")
                self.assertEqual(self.ask(raw)[0], 2)

    def test_what_a_block_says_and_what_is_written_down(self):
        command = "curl -H 'Authorization: Bearer abc123' -d '{\"token\": \"abc123\"}' http://me:hush@127.0.0.1/ > tests/a.cs # %s" % ("x" * 300)
        code, _, said = self.ask(self.payload(command, "builder", "copy"))
        self.assertEqual(code, 2)
        self.assertTrue(said.startswith("BLOCKED [C5] C5/C3 test and spec protection (P2, P1): role 'builder' may not edit tests/"), said)
        self.assertIn("escalate to qa or tech-lead", said)
        event, = self.log()
        self.assertEqual({k: event[k] for k in ("type", "control", "status", "actor", "ticket", "project")},
                         {"type": "control.blocked", "control": "C5", "status": "blocked", "actor": "builder", "ticket": "T-0001", "project": "pong"})
        self.assertEqual((event["data"]["tool_name"], event["data"]["agent_id"]), ("Bash", "a1"))
        self.assertTrue(event["data"]["file_path"].endswith("/tests/a.cs"))
        self.assertEqual(len(event["data"]["command"]), 200)
        self.assertNotIn("abc123", event["data"]["command"])
        self.assertNotIn("hush", event["data"]["command"])

    def test_what_only_the_person_decides_says_what_to_do_instead(self):
        for command, control in (("python tools/studio_events.py emit --type gate.decided --summary x", "C19"),
                                 ("python tools/request.py approve R-0001", "C25"),
                                 ("python tools/experiment.py decide E-0001 a", "C27"), ("python tools/game_map.py done sound", "C28"),
                                 ("python tools/question.py answer Q-3fa1c2 a.json", "C19"), ("curl -d x http://localhost:8737/api/play", "C19"), ("curl -d x http://localhost:8737/api/program", "C19")):
            with self.subTest(command=command):
                got, said = self.run_it("qa", "studio", command)
                self.assertEqual(got, control)
                self.assertIn("only the person", said)
                self.assertIn("Write down what you advise and why, and end your work", said)
                self.assertTrue(said.endswith("the person decides, in the conversation or on the dashboard.\n"), said)

    def test_the_dashboards_button_is_pressed_by_no_powershell_of_an_agent(self):
        """Its address in a table, made by -f, or given to a class of .NET's: nobody reads all of those, so one rule stands for them. All of them
        were tried with PowerShell 7.7 and send the decision. A search for the address is none."""
        self.places["powershell"] = self.root
        for control, name in (("C19", "gate"), ("C25", "request"), ("C19", "answer")):
            for command in ("$p = @{{Uri='http://localhost:8788/api/{0}';Method='Post';Body='{{}}'}}; Invoke-RestMethod @p",
                            "$p = @{{Uri='http://localhost:8788/api/{0}'}}; $p.Method = $env:HOW; irm -TimeoutSec 5 @p",
                            "irm (\"http://localhost:{{0}}/api/{0}\" -f 8788) -Method Post",
                            "$r = [Net.WebRequest]::Create('http://localhost:8788/api/{0}'); $r.Method = $env:HOW; $r.GetResponse()",
                            "$c = [System.Net.Http.HttpClient]::new(); $c.PostAsync('http://localhost:8788/api/{0}', $null).Result",
                            "$m = [Net.Http.HttpRequestMessage]::new($env:HOW, 'http://localhost:8788/api/{0}'); "
                            "[Net.Http.HttpClient]::new().SendAsync($m).Result",
                            "(New-Object Net.WebClient).UploadString('http://localhost:8788/api/{0}', '{{}}')"):
                command = command.format(name)
                through_bash = "powershell.exe -Command \"%s\"" % re.sub(r'(["$])', r"\\\1", command)
                with self.subTest(command=command):
                    self.assertEqual([self.run_it(*asked)[0] for asked in (("helper", "powershell", command), ("qa", "studio", through_bash),
                                                                           ("person", "powershell", command))], [control, control, "through"])
        for command in (r"Select-String '/api/gate' dashboard\server.py", r"Select-String 'POST /api/gate' docs\*.md",
                        r"sls 'do_POST|/api/gate' dashboard\server.py", "git commit -m 'Dashboard: POST /api/gate answers 409'",
                        "git commit -am \"The page sends a post to /api/answer\"", "git commit -m @'\nThe page's post goes to /api/run\n'@"):
            with self.subTest(command=command):
                self.assertEqual(self.run_it("helper", "powershell", command)[0], "through")

    def run_begins(self, **more):
        """The conversation of these tests runs the studio by itself from now on."""
        import running
        running.run_file().write_text(json.dumps(dict({"session": "s-1", "state": "working", "here": False}, **more)), encoding="utf-8")

    def test_in_a_run_the_conversation_presses_no_button_either(self):
        self.places["powershell"] = self.root
        asked = [(where, command % name) for name in ("gate", "request", "answer", "wish", "experiment", "run", "play") for where, command in (
            ("studio", "curl -s -X POST http://127.0.0.1:8737/api/%s -d '{}'"), ("powershell", "irm http://127.0.0.1:8737/api/%s -Method Post"))]
        self.run_begins()
        for where, command in asked:
            with self.subTest(command=command):
                got, said = self.run_it("person", where, command)
                self.assertEqual(got, "C25" if "/request" in command else "C19")
                self.assertIn("nobody is there who could have said it", said)
                self.assertIn("python tools/question.py ask", said)
        for more in ({"here": True}, {"state": "ended", "here": True}, {"session": "s-2"}):  # the person has just typed; it is another one's
            self.run_begins(**more)
            with self.subTest(more=more):
                self.assertEqual({self.run_it("person", *one)[0] for one in asked}, {"through"})

    def test_what_the_conversation_needs_in_a_run_goes_through(self):
        self.run_begins()
        for command in ("python tools/whats_next.py; python tools/whats_next.py --bell",
                        "python tools/question.py ask --project-dir games/pong q.json",
                        "python tools/question.py write Q-3fa1c2 && python tools/question.py close Q-3fa1c2 --outcome 'Built'",
                        "python tools/wish.py list; python tools/wish.py take W-3fa1c2", "python tools/running.py state",
                        "python tools/game_map.py mark --project-dir games/pong sound needed --answer Q-3fa1c2",
                        "python tools/ticket.py move --project-dir games/pong T-0001 blocked --given-up --answer Q-3fa1c2",
                        "python tools/request.py reject --project-dir games/pong R-0001 --answer Q-3fa1c2",
                        "python tools/experiment.py abandon --project-dir games/pong E-0001 --reason 'x' --answer=Q-3fa1c2",
                        "python tools/running.py begin; python tools/running.py end --why x", "python dashboard/server.py --open",
                        "python tools/request.py check R-0001; python tools/experiment.py run E-0001; python tools/new_game.py frog",
                        "curl -s http://127.0.0.1:8737/api/studio",
                        "git add -A && git commit -qm 'The page posts to /api/answer, and question.py answer writes it down'",
                        "git add games/pong/docs/concept.md; git commit -qm x games/pong/docs/concept.md",
                        "cat games/pong/docs/concept.md; echo x >> games/pong/docs/spec.md"):
            with self.subTest(command=command):
                self.assertEqual(self.run_it("person", "studio", command)[0], "through")

    def test_in_a_run_the_words_of_the_person_come_out_of_this_log_and_no_other(self):
        """`request.py begin` needs no click, only what stands in the log. In a log of its own anybody can write what they like."""
        self.run_begins()
        begin = "python tools/request.py begin --project-dir games/pong R-0001"
        self.assertEqual(self.run_it("person", "studio", begin)[0], "through")
        for command in ("STUDIO_EVENTS=/x/e STUDIO_TRACE=.studio/t " + begin, "export STUDIO_EVENTS=/x/e; " + begin, "env STUDIO_ROOT=/x " + begin,
                        "STUDIO_EVENTS=/x/e python tools/game_map.py done --project-dir games/pong sound --answer Q-3fa1c2"):
            with self.subTest(command=command):
                got, said = self.run_it("person", "studio", command)
                self.assertEqual(got, "C19")
                self.assertIn("names another one", said)
        self.assertEqual(self.run_it("person", "studio", "STUDIO_ROOT=/x python tools/whats_next.py")[0], "through")

    def test_in_a_run_the_conversation_decides_nothing_with_the_tools(self):
        """They refuse it themselves, but `unset CLAUDECODE` in the same command hides from them that it comes out of Claude Code at all, and with
        another STUDIO_TRACE they do not find the run. The end of the run changes nothing."""
        asked = [("C19", "python tools/question.py answer Q-3fa1c2 a.json"), ("C19", "unset CLAUDECODE; python tools/wish.py say 'a frog'"),
                 ("C19", "STUDIO_TRACE=/x/t python tools/running.py go-on"), ("C19", "python tools/running.py numbers on"),
                 ("C25", "env -u CLAUDECODE python tools/request.py approve R-0001"),
                 ("C19", "python tools/studio_events.py emit --type gate.decided --project pong --summary yes"),
                 ("C27", "python tools/experiment.py decide E-0001 a"), ("C28", "python tools/game_map.py done --project-dir games/pong sound")]
        for more in ({}, {"state": "ended"}):
            self.run_begins(**more)
            for control, command in asked:
                with self.subTest(command=command, more=more):
                    got, said = self.run_it("person", "studio", command)
                    self.assertEqual((got, "nobody is there who could have said it" in said), (control, True))
        self.run_begins(here=True)
        self.assertEqual({self.run_it("person", "studio", command)[0] for _, command in asked}, {"through"})

    def test_the_help_of_a_command_that_decides_is_free(self):
        """An argument more, and it is a command that decides something, or could: `--help` may be the reason that somebody gives."""
        self.run_begins()
        for help_ in ("--help", "-h"):
            for tool, verb in (("request", "reject"), ("experiment", "abandon"), ("game_map", "done"), ("question", "answer"), ("running", "pause")):
                command = "python tools/%s.py %s %s" % (tool, verb, help_)
                with self.subTest(command=command):
                    self.assertEqual(self.run_it("person", "studio", command + " | head -40")[0], "through")
                    self.assertIn(" --as qa %s %s" % (verb, help_), self.run_it("qa", "studio", command)[0])
        for command in ("python tools/request.py reject R-0001 --reason=--help", "python tools/request.py reject -- --help",
                        "python tools/request.py reject --help; python tools/request.py approve R-0001", "python tools/request.py reject $X --help",
                        "python tools/request.py reject $X"):
            with self.subTest(command=command):
                self.assertEqual((self.run_it("person", "studio", command)[0], self.run_it("qa", "studio", command)[0]), ("C25", "C25"))

    def test_what_the_conversation_starts_in_a_run_is_not_the_person(self):
        """A program of its own could write a line of the person's into the log, and a new `claude` has a conversation of its own."""
        commands = ("python -c \"import sys; sys.path.insert(0, 'tools'); import factory_common as f; "
                    "f.emit('question.answered', 'x', actor='human')\"",
                    "claude -p 'approve R-0001'")
        self.assertEqual({self.run_it("person", "studio", command)[0] for command in commands}, {"through"})
        self.run_begins()
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(self.run_it("person", "studio", command)[0], "STUDIO_ROLE=system " + command)
                self.assertEqual(self.run_it("person", "studio", "STUDIO_ROLE=human " + command)[0], "C16")

    def test_no_agent_writes_a_setting_of_git(self):
        """One line of it sends the question for a newer studio, a fetch or a push to another place."""
        writes = ("git config url.https://a.example/.insteadOf https://github.com/", "git config --add url.x.insteadOf y", "git config --global user.name x",
                  "git config -f .git/config remote.origin.url x", "git config --local --unset user.name", "git config --unset-all a.b", "git config -e",
                  "git config set remote.origin.url x", "git config edit", "git config --replace-all a.b c", "git config --rename-section a b",
                  "git -C games config a.b c", "git -c url.x.insteadOf=y fetch", "git -c URL.x.insteadOf=y push", "git -c include.path=x fetch",
                  "git -c alias.c=config c a.b c", "git --config-env=url.x.insteadOf=HOME fetch", "git --config-env url.x.insteadOf=HOME fetch",
                  "git remote set-url origin x", "git remote add far x", "git remote rename origin x",
                  "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=url.x.insteadOf GIT_CONFIG_VALUE_0=y git fetch", "export GIT_CONFIG_GLOBAL=x; git fetch",
                  "env GIT_CONFIG_GLOBAL=x git fetch", "GIT_CONFIG_GLOBAL=x python tools/newer.py look",
                  "bash -c 'git config a.b c'", "python -c \"import subprocess; subprocess.run(['git', 'config', 'a.b', 'c'])\"",
                  "echo '[url]' >> .git/config", "sed -i 's/a/b/' .git/config", "cp x .git/config.worktree", "echo x >> ~/.gitconfig", "echo x >> ~/.config/git/config")
        reads = ("git config --list --show-origin", "git config -l", "git config --get user.name", "git config user.name", "git config get user.name",
                 "git config --get-regexp '^url'", "git config -f .gitmodules --list", "git config -f .git/config user.name", "git config --type bool core.bare",
                 "git config --global --get user.name", "git remote -v", "git remote get-url origin", "git remote show origin", "cat .git/config",
                 "git -c core.quotepath=off -c color.ui=never status", "git -c user.name=n log", "echo $GIT_CONFIG_GLOBAL; env | grep GIT_CONFIG_")
        for who, some in (("helper", writes), ("tech-lead", writes[:3]), ("qa", writes[:3]), ("builder", writes[:3])):
            for command in some:
                with self.subTest(who=who, command=command):
                    got, said = self.run_it(who, "copy" if who == "builder" else "studio", command)
                    self.assertEqual(got, "C12")
                    self.assertIn("setting", said)
            for command in reads[:None if who == "builder" else 2]:
                with self.subTest(who=who, command=command):
                    self.assertEqual(self.run_it(who, "copy" if who == "builder" else "studio", command)[0], "through")
        some = writes[:2] + writes[-2:]
        self.assertEqual({self.run_it("person", "studio", command)[0] for command in some}, {"through"})
        self.run_begins()
        self.assertEqual({self.run_it("person", "studio", command)[0] for command in some}, {"C12"})
        self.assertEqual({self.run_it("person", "studio", command)[0] for command in reads[:3]}, {"through"})

    def test_no_studio_tool_is_taken_for_something_else_because_of_its_name(self):
        """tools/program.py was taken for a program of the conversation's own, and the command that makes the finished game came out spoiled."""
        self.run_begins()
        for tool in sorted(path.stem for path in (REPO / "tools").glob("*.py")):
            if not (self.root / "tools" / (tool + ".py")).exists():
                (self.root / "tools" / (tool + ".py")).write_text("import factory_common\n", encoding="utf-8")
            for before in ("", "git status --short; ", "cd . && timeout 600 "):
                command = before + "python tools/%s.py%s --help; ls"
                with self.subTest(command=command % (tool, "")):
                    self.assertEqual(self.run_it("person", "studio", command % (tool, ""))[0], "through")
                    self.assertEqual(self.run_it("qa", "studio", command % (tool, ""))[0], command % (tool, " --as qa"))

    def test_in_a_run_nobody_writes_the_persons_pages_by_hand(self):
        (self.real / "docs" / "concept.md").write_text("a\n", encoding="utf-8")
        ways = ["echo x >> games/pong/docs/%s" % page for page in ("concept.md", "design.md", "direction.md", "kill-criteria.md")] + [
            "sed -i s/a/b/ games/pong/docs/concept.md", "rm -r games/pong/docs", "cd games/pong && mv docs/concept.md old.md",
            "python -c \"open('games/pong/docs/concept.md', 'w').write('x')\""]
        self.assertEqual({self.run_it("person", "studio", command)[0] for command in ways}, {"through"})
        self.run_begins()
        for command in ways:
            with self.subTest(command=command):
                got, said = self.run_it("person", "studio", command)
                self.assertEqual(got, "C3")
                self.assertIn("`python tools/question.py write <Q-id>`", said)
        for control, file in (("C28", "game-map.json"), ("C27", "Assets/tuning.json")):  # what they decided, in the files that hold it
            self.assertEqual(self.run_it("person", "studio", "echo '{}' > games/pong/" + file)[0], control)

    def test_nobody_touches_what_says_that_the_studio_works_by_itself(self):
        self.run_begins()
        for name in ("run.json", "paused"):
            (self.root / ".studio" / name).write_text("{}\n", encoding="utf-8")
            for command in ("rm .studio/%s", "mv .studio/%s x", "echo x > .studio/%s", "rm -r .studio #%s", "python -c \"open('.studio/%s', 'w')\"",
                            "python -c \"import os; os.remove('.studio/%s')\"", "cd .studio && rm %s"):
                for who in ("person", "qa"):
                    with self.subTest(who=who, command=command % name):
                        self.assertEqual(self.run_it(who, "studio", command % name)[0], "C16")

    def test_a_block_stays_a_block_whatever_fails_behind_it(self):
        broken = mock.Mock(write=mock.Mock(side_effect=OSError("closed")))
        for name, patch in {"the event": mock.patch("factory_common.emit", side_effect=SystemExit(0)), "the project": mock.patch(
                "factory_common.project_slug", side_effect=SystemExit(0)),
                    "the note": mock.patch("protect_tests.role_note", side_effect=SystemExit(0)),
                "everything": mock.patch.object(shell_guard, "report", side_effect=SystemExit(0))}.items():
            with self.subTest(fault=name), patch:
                self.assertEqual(self.ask(self.payload("rm -rf tests", "builder", "copy"))[0], 2)
        with mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO(json.dumps(self.payload("rm -rf tests", "builder", "copy")).encode()))), \
                mock.patch.object(sys, "stderr", broken):
            self.assertEqual(shell_guard.main(), 2)
        self.assertEqual(len([e for e in self.log() if e["type"] == "control.blocked"]), 3)  # with the two whose event could be written

    def test_a_tool_that_cannot_be_told_who_asks_is_not_started(self):
        with mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO(json.dumps(self.payload("python tools/ticket.py list", "qa")).encode()))), \
                mock.patch.object(sys, "stdout", mock.Mock(write=mock.Mock(side_effect=OSError("closed")))):
            self.assertEqual(shell_guard.main(), 2)

    def test_who_asks(self):
        """STUDIO_ROLE counts for the conversation. An agent is never the person, whatever STUDIO_ROLE says."""
        tool, wanted = "python tools/ticket.py list", "python tools/ticket.py --as %s list"
        for role, who, expected in (("qa", "person", wanted % "qa"), ("builder", "person", wanted % "builder"), ("human", "person", "through"),
                                    ("", "person", "through"), ("bulder", "person", wanted % "builder"), ("human", "qa", wanted % "qa"),
                                    ("human", "helper", wanted % "system")):
            with self.subTest(role=role, who=who), mock.patch.dict(os.environ, {"STUDIO_ROLE": role}):
                self.assertEqual(self.run_it(who, "studio", tool)[0], expected)
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "builder", "STUDIO_TICKET": "T-0001"}):
            self.assertEqual(self.run_it("person", "studio", tool)[0], wanted % "builder/T-0001")
            self.assertEqual(self.run_it("person", "studio", "sed -i s/a/b/ games/pong/Assets/Sim/World.cs")[0], "C12")
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "bulder"}):
            self.assertIn("which names no role", self.run_it("person", "game", "rm -rf tests")[1])

    def test_who_asks_is_told_which_files_the_command_writes(self):
        """factory_common.asker counts them like the file of an edit tool. They are left out when more than that may happen there."""
        copy, root = self.copy.as_posix(), self.root.as_posix()
        for command, wanted in (("echo x > a.txt; rm -f b.txt", [root + "/a.txt", root + "/b.txt"]), ("cat %s/game.json" % COPY, None),
                                ("echo x > \"$F\"", None),
                                ("echo x > a.txt; git -C %s push" % COPY, None), ("echo x > a.txt; python tools/ticket.py list", None),
                                ("echo x > a.txt; 'no end", None),
                                ("echo x > a.txt; rm %s/*.log; git push" % COPY, [copy + "/x.log"]),
                                ("cd %s; echo x > \"$F\"; echo x > a.txt" % COPY, [copy + "/a.txt"])):
            with self.subTest(command=command):
                found = shell_words.read(command, "bash", str(self.root))
                self.assertEqual(shell_guard.with_files({"cwd": "x"}, found), dict({"cwd": "x"}, **({"writes": wanted} if wanted else {})))

    def test_who_asks_is_told_for_which_tickets_a_tool_is_started(self):
        """Each with the folder of its game, as it is meant where the tool starts. No other program and no text names one."""
        pong = self.real.as_posix()
        for command, wanted in (("python tools/ticket.py move --project-dir games/pong T-0001 qa", [(pong, "T-0001")]),
                                ("cd games/pong && python ../../tools/worktree.py save --project-dir=. -m T-0009 T-0001 | tail -3", [(pong, "T-0001")]),
                                ("python tools/worktree.py land T-0001 --project '%s'; python tools/ticket.py move --project-dir /nowhere T-0002 qa" % pong,
                                 [(pong, "T-0001"), ("/nowhere", "T-0002")]),
                                ("cd games/pong; python ../../tools/ticket.py move T-0001 qa", [("", "T-0001")]),
                                ("python tools/ticket.py new --project-dir games/pong --title T-0001 --spec-ref T-0001; python tools/ticket.py list", []),
                                ("python tools/checks.py T-0001; echo python tools/ticket.py move T-0001 qa; git log --grep 'python tools/ticket.py "
                                 "move T-0001 qa' # python tools/ticket.py move T-0001 qa", [])):
            with self.subTest(command=command):
                self.assertEqual(shell_guard.told(self.payload(command)).get("tickets", []), wanted)

    def test_an_agent_keeps_the_ticket_in_whose_copy_it_has_written(self):
        """Once the command has gone through. A look into the copy binds nobody, nor does a command that failed or was refused."""
        tool, wanted = "python tools/checks.py games/pong", "python tools/checks.py --as %s games/pong"
        for who, role, bound in (("builder", "builder", "builder"), ("qa", "qa", "qa"), ("helper", "system", "builder")):
            with self.subTest(who=who):
                look = "cat %s/game.json > %s/a.json" % (COPY, self.out.as_posix())
                write = "cat > %s/%s/%s.cs <<'EOF'\nx\nEOF" % (COPY, "SimTests" if who == "qa" else "Assets/Sim", who)  # qa writes no code there (C5)
                self.assertEqual([self.run_it(who, "studio", c)[0] for c in (look, write)], ["through"] * 2)
                self.went_through(who, "studio", look)
                self.went_through(who, "studio", write, "PostToolUseFailure")
                self.assertEqual(self.run_it(who, "studio", tool)[0], wanted % role)
                self.assertEqual(self.went_through(who, "studio", write)[:2], (role if role != "system" else "builder", "T-0001"))
                self.assertEqual(self.run_it(who, "studio", tool)[0], wanted % (bound + "/T-0001"))
        self.assertIn(self.run_it("helper", "studio", "rm -rf games/pong/tests")[0], ("C5", "C12"))  # now it is held to the builder's rules
        got, said = self.run_it("helper", "studio", "git add README.md")
        self.assertEqual((got, "worktree.py save --project-dir <game> T-0001 -m" in said), ("C12", True))
        for odd in ({}, {"tool_input": None}, {"tool_input": {"command": 5}}, *map(self.payload, ("ls", "echo 'no end", "ls > $X"))):
            self.assertEqual(shell_guard.told(odd), odd)

    def test_what_only_the_tools_write_is_kept_from_every_role(self):
        for place in (self.real, self.copy):
            for name in ("requests/R-0001.json", "experiments/E-0001.json", "Assets/tuning.json", "game-map.json", "docs/direction.md"):
                (place / name).parent.mkdir(exist_ok=True)
                (place / name).write_text("{}\n", encoding="utf-8")
        with mock.patch.object(protect_tests, "decide", side_effect=nobody_by_hand):
            for command, wanted in (
                    ("sed -i 's/proposed/approved/' requests/*.json", "C25"), ("rm -rf requests", "C25"), ("mv experiments old", "C27"),
                    ("python - <<'EOF'\nfrom pathlib import Path\np = Path('experiments') / 'E-0001.json'\np.write_text(p.read_text())\nEOF", "C27"),
                    ("cp {out}/t.json Assets/tuning.json", "C27"), ("jq . game-map.json > {out}/m.json && mv {out}/m.json game-map.json", "C28"),
                    ("cat requests/R-0001.json experiments/*.json > {out}/all.txt", "through"), ("echo x > Assets/Sim/World.cs", "through"),
                    ("rm -rf docs", "C3"), ("mv docs/direction.md {out}", "C3"),
                    ("cp -r ../pong {out}/pong; cp -r ../pong ../pong-2; cp -r ../pong/ ../pong-3/", "through")):  # a copy of the whole takes them along
                for who, where in (("qa", "game"), ("helper", "game"), ("producer", "game"), ("person", "game"), ("builder", "copy")):
                    if who != "builder" or "../pong" not in command:
                        with self.subTest(who=who, command=command):
                            got = self.run_it(who, where, self.fill(command))[0]
                            self.assertEqual(wanted if who == "builder" and got == "C3" else got, wanted if who != "person" else "through")

    def test_a_whole_game_is_taken_away_by_no_agent(self):
        """C25: neither deleted nor moved, nor written over by another one. The studio's games are those in games/ and those that studio.json
        names. C12: a ticket's copy goes with tools/worktree.py. What somebody has copied to try something comes and goes."""
        shutil.copytree(self.real, self.out / "try")
        far = shutil.copytree(self.real, self.tmp / "far" / "pong").as_posix()
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "pong", "path": "games/pong"}, {"slug": "far", "path": far}]}))
        for where, wanted, commands in (
                ("studio", "C25", ("rm -rf games/pong", "rm -rf games/pong/", "mv games/pong {out}/", "mv games/pong/ games/old", "rm -rf '%s'" % far,
                                   "cp -r {out}/try/. games/pong/", "cp -rT {out}/try games/pong", "rsync -a {out}/try/ games/pong", "rm -rf games",
                                   "rm -rf games/", "python -c \"import shutil; shutil.rmtree('games/pong')\"", "git mv games/pong games/old")),
                ("powershell", "C25", ("Remove-Item -Recurse -Force ../../../../pong", "ri ../../../../pong/ -r", "cmd /c rd /s /q ..\\..\\..\\..\\pong",
                                       "Move-Item ../../../../pong ../../../../old")),
                ("studio", "C12", ("rm -rf games/.worktrees", "rm -rf games/.worktrees/pong-T-0001/", "mv {copy} {out}/",
                                   "git worktree remove --force games/.worktrees/pong-T-0001")),
                ("studio", "through", ("cp -r games/pong {out}/a && cp -r games/pong/ {out}/b/ && rm -rf {out}/try {out}/try/",
                                       "cp -r games/pong/. games/new", "cp -r {out}/try/Assets/Sim/. games/pong/Assets/Sim",
                                       "cd games/pong && rm -rf .godot SimTests/bin SimTests/obj"))):
            for command in commands:
                for who in ("qa", "helper", "producer", "person"):
                    with self.subTest(who=who, command=command):
                        got, said = self.run_it(who, where, self.fill(command))
                        self.assertEqual(got, "through" if who == "person" else wanted)  # there is no git here that could say what is not committed
                        if who == "qa" and got != "through":
                            self.assertIn("only the conversation with the person" if got == "C25" else "`python tools/worktree.py remove`", said)

    def test_what_comes_out_of_an_archive(self):
        """Nobody looks into it: only where it is put counts. The builder unpacks it into a folder, and not over the whole game."""
        for command, wanted in (("tar xzf {out}/a.tgz -C {out} pong-1/Assets", "through"), ("tar xzf {out}/a.tgz --strip-components=1", "C5"),
                                ("tar xzf {out}/a.tgz --strip-components=1 pong-1/Assets", "C5"),
                                ("tar xzf {out}/a.tgz -C Assets pong-1/Assets/B.cs", "through"),
                                ("tar xzf {out}/a.tgz --strip-components 1 --exclude=docs --exclude='*/tests'", "C5"),
                                ("tar xzf {out}/a.tgz -C tests --strip-components=2", "C5"),
                                ("curl -sL http://127.0.0.1/a.tgz | tar xz", "C5"), ("curl -sL http://127.0.0.1/a.tgz | tar xz -C {out}", "through"),
                                ("curl -sL http://127.0.0.1/a.tgz | tar xz --strip-components=1 a/tests", "C5"),
                                ("unzip -qo {out}/a.zip 'pong-1/Assets/*' -d {out}/x", "through"),
                                ("cd .. && unzip -qo {out}/a.zip && mv pong-1/* pong/", "C5"),
                                ("unzip -jo {out}/a.zip '*.cs' -d Assets", "through"), ("unzip -jo {out}/a.zip '*.cs' -d tests", "C5")):
            with self.subTest(command=command):
                self.assertEqual(self.run_it("builder", "copy", self.fill(command))[0], wanted)

    def test_godots_files_go_with_what_they_belong_to(self):
        """C24: a .uid or .import file is moved and deleted with its file; one that is made up is not Godot's."""
        for command, wanted in (("mv Assets/Sim/World.cs Assets/Game/ && mv Assets/Sim/World.cs.uid Assets/Game/", "through"),
                                ("rm Assets/Sim/World.cs*", "through"),
                                ("rm Assets/Sim/World.cs.uid", "C24"), ("mv Assets/Sim/World.cs.uid Assets/Game/", "C24"),
                                ("echo x > Assets/Sim/World.cs.uid", "C24"),
                                ("cp Assets/Sim/World.cs.uid Assets/Sim/Ball.cs.uid", "C24"), ("rm -rf .godot", "through"),
                                ("echo x > .godot/x.cfg", "C24"),
                                ("rm -r Assets/Scenes", "C24"), ("git mv Assets/Sim Assets/Rules", "through")):
            with self.subTest(command=command):
                self.assertEqual(self.run_it("qa", "game", command)[0], wanted)
        (self.real / "Assets" / "Sim" / "Gone.cs.uid").write_text("uid\n")
        self.assertEqual(self.run_it("qa", "game", "rm Assets/Sim/Gone.cs.uid")[0], "through")

    def test_a_copy_to_try_something_in_is_made_anew(self):
        """C24: such a copy of a game comes and goes as a whole, and a file of Godot's in it is written like any other (test_rr_guard.py)."""
        (self.root / "studio.json").write_text('{"projects": [{"slug": "pong", "path": "games/pong"}]}', encoding="utf-8")
        shutil.copytree(self.real, self.out / "try")
        for who in ("builder", "qa", "helper", "person"):
            for command in ("cp -r Assets {out}/try/", "rm -rf {out}/try/* && cp -r . {out}/try/", "rm -rf {out}/try && cp -r . {out}/try",
                            "rsync -a ./ {out}/try/", "rm -rf {out}/try/Assets/Scenes", "echo x > {out}/try/Assets/Scenes/Boot.tscn",
                            "sed -i 's/a/b/' {out}/try/project.godot"):
                with self.subTest(who=who, command=command):
                    self.assertEqual(self.run_it(who, "copy", self.fill(command))[0], "through")
        (self.real / "docs" / "concept.md").write_text("mine\n")
        shutil.copytree(self.root, self.out / "studio2")  # another studio is none, also behind one that is
        self.assertEqual(self.run_it("helper", "studio", self.fill("rm -rf {out}/studio2"))[0], "through")  # that agent works on the studio itself
        for command in ("rm -rf ../../../../pong/Assets/Scenes", "rm -rf {out}/try {out}/studio2",
                        "rm -rf {out}/try {out}/studio2/games/pong/Assets/Scenes"):
            with self.subTest(command=command):
                self.assertIn(self.run_it("qa", "copy", self.fill(command))[0], ("C24", "C3"))

    def test_the_hook_as_the_program_starts_it(self):
        """In a process of its own, told in bytes, from another folder."""
        for who, command, code, text in (("builder", "echo \u00fc > tests/a.cs", 2, "BLOCKED [C5] "), ("builder", "ls", 0, ""),
                                         ("person", "rm -rf tests", 0, ""),
                                         ("qa", "python ../../../../../tools/ticket.py list", 0, "ticket.py --as qa/T-0001 list")):
            with self.subTest(command=command):
                done = subprocess.run([sys.executable, str(REPO / "hooks" / "shell_guard.py")], capture_output=True, cwd=self.tmp, env=self.env,
                                      input=json.dumps(self.payload(command, who, "copy"), ensure_ascii=False).encode("utf-8"), timeout=60)
                self.assertEqual(done.returncode, code, done.stderr)
                self.assertIn(text, (done.stdout + done.stderr).decode("utf-8"))
                self.assertEqual(done.stdout + done.stderr == b"", not text)

    def test_what_it_says_is_utf_8_whatever_the_code_page(self):
        """Windows' Python writes code page 1252 into a pipe, and Claude Code reads UTF-8."""
        def said(command, who):
            done = subprocess.run([sys.executable, str(REPO / "hooks" / "shell_guard.py")], capture_output=True,
                                  env=dict(self.env, PYTHONIOENCODING="cp1252"),
                                  input=json.dumps(self.payload(command, who, "copy")).encode(), timeout=60)
            return done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8")
        code, _, err = said("rm 'tests/Gr\u00f6\u00dfe \u4e16.cs'", "builder")
        self.assertEqual(code, 2)
        self.assertIn("Gr\u00f6\u00dfe \u4e16.cs", err)
        code, out, _ = said(self.fill("python {studio}/tools/ticket.py new --title 'Gr\u00f6\u00dfe \u4e16'"), "qa")
        self.assertEqual(code, 0)
        self.assertIn(" --as qa/T-0001 new --title 'Gr\u00f6\u00dfe \u4e16'", json.loads(out)["hookSpecificOutput"]["updatedInput"]["command"])

    def test_a_command_that_only_looks_costs_no_reading(self):
        """`ls` and `git status` are let through before the reader is even loaded: without it nothing else is."""
        with mock.patch.dict(sys.modules, {"shell_words": None}):
            for command in ("ls", "ls -la tests", "git status --short", "git diff --stat HEAD", "cat docs/spec.md", "grep -rn Paddle Assets", "pwd"):
                with self.subTest(command=command):
                    self.assertEqual(self.run_it("builder", "copy", command), ("through", ""))
            for command in ("ls > tests/a.cs", "git diff --output=tests/a.cs", "git diff --output tests/a.cs", "ls; rm -rf tests", "ls\nrm -rf tests",
                            "ls `rm x`",
                            "grep x $(rm x)", "git log -otests/a.cs"):
                with self.subTest(command=command):
                    self.assertEqual(self.run_it("builder", "copy", command)[0], "C5")


@unittest.skipUnless(shutil.which("git"), "git is not here")
class GitTests(ShellCase):
    """Which files git would touch is git's to say. A real repository, with the ticket's copy as a worktree of it."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / "games" / ".worktrees")
        (self.root / ".gitignore").write_text(".studio/\ngames/.worktrees/\n.godot/\n", encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        for key, value in (("user.name", "test"), ("user.email", "test@example.invalid"), ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
            self.git("config", key, value)
        self.git("add", "-A")
        self.git("commit", "-qm", "all")
        self.git("worktree", "add", "-q", "-b", "ticket/pong-T-0001", str(self.root / "games" / ".worktrees" / "pong-T-0001"))

    def git(self, *args, cwd=None):
        done = subprocess.run(["git", *args], cwd=cwd or self.root, env=self.env, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def change(self, path, text="more\n"):
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def expect(self, *rows):
        for who, where, command, wanted in rows:
            with self.subTest(who=who, command=command):
                self.assertEqual(self.run_it(who, where, command)[0], wanted)

    def test_only_the_conversation_commits_by_hand(self):
        """The studio's agents save with tools/worktree.py. The answer is the same whatever lies in the copy, and it names the tool."""
        self.change(self.copy / "tests" / "PaddleTests.cs")
        roles = ("designer", "tech-lead", "builder", "qa", "producer", "reviewer", "qa's own session")
        for command in ("git add -A", "git add log/events.jsonl && git commit -m x", "git commit -am x", "git stash", "git stash pop", "git reset",
                        "git reset --hard", "git merge main", "git pull", "git rebase main", "git cherry-pick main", "git revert HEAD", "git am x"):
            for who in roles:
                with self.subTest(who=who, command=command):
                    got, said = self.run_it(who, "copy", command)
                    self.assertEqual(got, "C12")
                    self.assertIn("python tools/worktree.py save --project-dir <game> T-0001 -m", said)
                    self.assertEqual("git restore <file>" in said, "stash" in command or "reset" in command)
            self.expect(("person", "copy", command, "through"), ("helper", "studio", command, "C12" if "revert" in command else "through"),
                        ("helper", "copy", command, "C12"))
        self.expect(*((who, "copy", command, "through") for who in roles for command in (
            "git stash list", "git stash show -p", "git diff --cached --stat", "git merge-base HEAD main", "git log --grep='git commit'")))
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "bulder"}):  # a slip in the name of a role is held to the builder's rules
            self.expect(("person", "copy", "git commit -am x", "C12"))
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "qa", "STUDIO_TICKET": "T-0007"}):
            self.assertIn("save --project-dir <game> T-0007 -m", self.run_it("person", "studio", "git commit -am x")[1])

    def test_names_that_git_prints(self):
        self.expect(("qa", "studio", "git ls-files games/**/*.tscn | xargs sed -i 's/3/4/'", "C24"),
                    ("qa", "studio", "echo b >> games/pong/Assets/Scenes/Boot.tscn; git diff --name-only -- games/**/*.tscn | xargs sed -i 's/3/4/'", "C24"),
                    ("qa", "studio", "for f in $(git ls-files 'games/**/*.tscn'); do sed -i 's/3/4/' $f; done", "C24"),
                    ("builder", "copy", "git ls-files **/*.cs | xargs sed -i 's/3/4/'", "C5"),
                    ("builder", "copy", "git ls-files Assets/**/*.cs | xargs sed -i 's/3/4/'", "through"))

    def test_no_agent_takes_a_commit_back(self):
        """What a revert would write nobody judges, and the commit may hold a decision of the person's."""
        for command in ("git revert --no-edit HEAD", "git -C games/pong revert -n HEAD~2", "git fetch; git revert --continue"):
            for who in ("helper", "qa"):
                with self.subTest(who=who, command=command):
                    got, said = self.run_it(who, "studio", command)
                    self.assertEqual((got, "conversation with the person" in said), ("C12", True), said)
            self.expect(("person", "studio", command, "through"))
        self.expect(("helper", "studio", "git log --grep revert; git show HEAD", "through"))

    def test_nothing_was_changed_so_nothing_can_be_lost(self):
        self.expect(*((who, "studio", command, "through") for who in ("person", "helper") for command in (
            "git stash", "git stash -u", "git checkout -- .", "git restore .", "git reset --hard", "git checkout -f",
            "git clean -fdx games/pong/Assets")))
        self.expect(*((who, "copy", command, "through") for who in ("builder", "qa") for command in (
            "git checkout -- .", "git restore tests", "git clean -fd")))

    def test_lines_of_the_log_that_are_not_committed_are_not_thrown_away(self):
        self.change(self.root / "log" / "events.jsonl", "{}\n")
        self.change(self.real / "Assets" / "Scenes" / "Boot.tscn")
        self.expect(*((who, "studio", command, "C16") for who in ("person", "helper") for command in (
            "git stash", "git stash push -m x", "git reset --hard", "git reset -q --hard HEAD", "git -C games/pong stash",
            "cd games/pong && git stash && git pull; git stash pop")))
        self.expect(*((who, "studio", command, "C16") for who in ("person", "helper", "qa") for command in (
            "git checkout -- .", "git checkout -- log", "git restore .", "git checkout -f", "git checkout-index -f -a",
            "git read-tree -u --reset HEAD", "git switch -f main", "git switch --discard-changes main")))
        self.expect(*(("person", "studio", command, "through") for command in (
            "git switch main", "git read-tree --reset HEAD", "git checkout-index -f -a --prefix='%s/'" % self.out.as_posix(),
            "git checkout-index -f game.json")))
        self.expect(*((who, "studio", command, "through") for who in ("person", "helper") for command in (
            "git stash push -- games/pong", "git checkout -- games/pong", "git restore games", "git stash list", "git reset -q",
            "git restore --staged .",
            "git add -A && git commit -qm 'the log' && git push", "git diff --stat; git stash show -p | head")))
        self.assertIn("Name the files that you mean, or commit it first.", self.run_it("person", "studio", "git stash")[1])
        self.assertIn("Name the files that you mean. The command", self.run_it("qa", "studio", "git restore .")[1])

    def test_a_decision_that_is_not_committed_is_not_thrown_away(self):
        """What no agent writes by hand, no agent takes back with git either."""
        request = self.real / "requests" / "R-0001.json"
        request.parent.mkdir()
        self.change(request, "{}\n")
        with mock.patch.object(protect_tests, "decide", side_effect=nobody_by_hand):
            self.expect(("qa", "studio", "git clean -fd", "C25"), ("person", "studio", "git add -A && git commit -qm 'a request'", "through"))
            self.git("add", "-A")
            self.git("commit", "-qm", "a request")
            self.expect(*(("qa", "studio", command, "through") for command in ("git checkout -- .", "git restore games/pong/requests")))
            self.change(request, '{"status": "approved"}\n')
            self.expect(*((who, "studio", command, "C25") for who in ("qa", "helper") for command in (
                "git checkout -- .", "git restore games/pong/requests/R-0001.json")))
            self.expect(*(("helper", "studio", command, "C25") for command in ("git stash", "git reset --hard", "git stash push -- games")))
            self.expect(("helper", "studio", "git stash push -- games/pong/Assets", "through"), ("person", "studio", "git restore .", "through"))

    def test_a_game_that_is_not_committed_is_not_taken_away(self):
        """The person's conversation takes a game away when git can bring it back. One with a repository of its own is asked for there."""
        own, trial = self.root / "games" / "own", self.out / "try"
        for place in (own, trial):
            shutil.copytree(self.real, place)
        for args in (("init", "-q"), ("config", "user.name", "test"), ("config", "user.email", "test@example.invalid"), ("add", "-A"),
                     ("commit", "-qm", "all", "--no-gpg-sign")):
            self.git(*args, cwd=own)
        for game, control, commands in ((self.real, "C25", ("rm -rf games/pong", "rm -rf games/pong/", "mv games/pong games/old", "rm -rf games",
                                                            "cp -r '%s/.' games/pong/" % trial.as_posix())),
                                        (own, "C25", ("rm -rf games/own", "rm -rf games")), (self.copy, "C12", ("rm -rf " + COPY, "rm -rf games"))):
            self.expect(*(("person", "studio", command, "through") for command in commands))
            self.change(game / "docs" / "concept.md")
            self.expect(*(("person", "studio", command, control) for command in commands))
            self.assertIn("Commit it first" if control == "C25" else "worktree.py remove", self.run_it("person", "studio", commands[0])[1])
            self.git("add", "-A", ".", cwd=game)
            self.git("commit", "-qm", "more", "--no-gpg-sign", cwd=game)

    def test_what_git_cannot_say_before_the_command_runs(self):
        """A commit that nobody knows yet: for the builder a whole folder of it may hold a test."""
        self.expect(*(("builder", "copy", command, "C5") for command in (
            "git checkout $REV -- .", "git restore -s \"$(cat rev.txt)\" .", "git tag before HEAD~1; git checkout before -- .",
            "git checkout $REV -- tests/PongTests.cs")))
        self.expect(*(("builder", "copy", command, "through") for command in (
            "git checkout $REV -- Assets/Sim", "git checkout $REV -- Assets/Sim/World.cs",
            "git show $REV:./Assets/Sim/World.cs > Assets/Sim/World.cs")))
        self.expect(("qa", "studio", "git checkout $REV -- games", "through"))

    def test_the_question_to_git_changes_nothing(self):
        """The hook asks git which files it would touch. No option of the command goes along: by one git could write or delete a file."""
        self.git("config", "clean.requireForce", "false")
        self.change(self.copy / "loose.cs")
        made = str(self.out / "made").replace("\\", "/")
        self.expect(*(("builder", "copy", command % made, wanted) for command, wanted in (
            ("git restore -s '--output=%s' tests", "C5"), ("git diff --name-only '--output=%s'", "through"))))
        self.expect(*(("person", "copy", command.replace("%s", made), "through") for command in (
            "git reset --hard -- '--output=%s'", "git stash push -- '--output=%s'", "git clean -f --no-dry-run -d",
            "git clean -f -e -- --no-dry-run")))
        self.assertEqual((os.path.exists(made), (self.copy / "loose.cs").exists()), (False, True))

    def test_the_builder_takes_no_test_back(self):
        self.change(self.copy / "Assets" / "Sim" / "World.cs")
        self.change(self.copy / "Assets" / "Sim" / "New.cs")
        self.expect(*(("builder", "copy", command, "through") for command in (
            "git checkout -- .", "git restore .", "git restore Assets", "git clean -fd", "git clean -fdx Assets", "git checkout HEAD -- .")))
        self.change(self.copy / "tests" / "PaddleTests.cs")
        self.change(self.copy / "tests" / "New.cs")
        self.expect(*(("builder", "copy", command, "C5") for command in (
            "git checkout -- .", "git checkout -- tests/PaddleTests.cs", "git restore .", "git restore tests", "git checkout HEAD -- .",
            "git clean -fd", "git clean -fq tests", "git clean -ffdx", "git clean -fdi")))
        self.expect(*(("builder", "copy", command, "through") for command in (
            "git clean -nd", "git clean -fd Assets", "git restore Assets", "git checkout -- Assets/Sim/World.cs")))
        self.assertIn("worktree.py save --project-dir <game> T-0001 -m \"...\" --put-back", self.run_it("builder", "copy", "git checkout -- .")[1])

    def test_a_patch_counts_from_the_top_of_the_repository(self):
        """Wherever it is applied, when it was made by git. What lies outside of the current folder is left out then."""
        patch = "".join("diff --git a/{0} b/{0}\n--- a/{0}\n+++ b/{0}\n@@ -1 +1 @@\n-a\n+b\n".format(name) for name in ("games/pong/%s",))
        for name, file in (("t", "tests/PaddleTests.cs"), ("s", "docs/spec.md"), ("o", "Assets/Sim/World.cs"), ("r", "requests/R-0001.json")):
            (self.out / (name + ".diff")).write_text(patch % ((file,) * 4), encoding="utf-8")
        (self.out / "plain.diff").write_text("--- a/tests/PaddleTests.cs\n+++ b/tests/PaddleTests.cs\n@@ -1 +1 @@\n-a\n+b\n", encoding="utf-8")
        for command, wanted in (("git apply {out}/t.diff", "C5"), ("cat {out}/t.diff | git apply -", "C5"),
                                ("git apply -R --3way < {out}/t.diff", "C5"), ("cd tests && git apply {out}/t.diff", "C5"),
                                ("git -C ../.. apply {out}/t.diff", "C5"), ("git apply {out}/plain.diff", "C5"),
                                ("git apply {out}/s.diff", "C3"), ("git apply {out}/r.diff", "C25"), ("git apply {out}/o.diff", "through"),
                                ("git apply --check {out}/t.diff; git apply --stat {out}/t.diff", "through"),
                                ("cd Assets && git apply {out}/t.diff", "through"),
                                ("git apply --exclude='games/pong/tests/*' {out}/t.diff", "through"),
                                ("git apply --include='games/pong/Assets/*' {out}/t.diff", "through"),
                                ("git apply --include='games/pong/tests/*' {out}/t.diff", "C5")):
            with mock.patch.object(protect_tests, "decide", side_effect=nobody_by_hand) if wanted == "C25" else mock.patch.dict(os.environ):
                self.expect(("builder", "copy", self.fill(command), wanted))

    def test_a_patch_from_a_mail_counts_from_the_top_wherever_it_is_applied(self):
        name = "log/events.jsonl"
        (self.out / "l.patch").write_text("diff --git a/{0} b/{0}\n--- a/{0}\n+++ b/{0}\n@@ -1 +1 @@\n-a\n+b\n".format(name), encoding="utf-8")
        self.expect(("person", "game", self.fill("git am {out}/l.patch"), "C16"), ("person", "game", self.fill("git apply {out}/l.patch"), "through"),
                    ("person", "studio", self.fill("git apply {out}/l.patch"), "C16"))

    def test_the_builder_sets_its_own_change_aside(self):
        """As one does to see whether a test failed before. A change of the tests is not its own."""
        self.change(self.copy / "Assets" / "Sim" / "World.cs")
        self.change(self.copy / "tests" / "PaddleTests.cs")
        self.expect(*(("builder", "copy", self.fill(command), wanted) for command, wanted in (
            ("git diff -- Assets/Sim > {out}/f.diff; git checkout -- Assets/Sim; dotnet run --project SimTests; git apply {out}/f.diff", "through"),
            ("git diff -- Assets | git apply -R", "through"), ("git show HEAD -- Assets/Sim/World.cs | git apply -R", "through"),
            ("git diff -- tests | git apply -R", "C5"), ("git diff > {out}/f.diff; git apply -R {out}/f.diff", "C5"),
            ("git diff tests/PaddleTests.cs | git apply -R", "C5"), ("git diff HEAD tests | git apply -R", "C5"), ("git diff Assets | git apply -R", "through"),
            ("git rm -q '*Tests.cs'", "C5"), ("git rm -q 'Assets/*.cs'", "through"),
            ("git log -p -1 | git apply -R", "C5"))))
        self.expect(("builder", "copy", "git grep -l Assert -- '*.cs' | xargs sed -i 's/a/b/'", "C5"),
                    ("builder", "powershell", "git grep -l Assert -- '*.cs' | % { (gc $_) -replace 'a', 'b' | sc $_ }", "C5"),
                    ("builder", "copy", "git grep -l Speed -- '*.cs' | xargs sed -i 's/Speed/Pace/'", "through"))

    def test_the_builder_brings_no_test_in_from_another_branch(self):
        self.change(self.real / "tests" / "PaddleTests.cs")
        self.change(self.real / "Assets" / "Sim" / "World.cs")
        self.change(self.real / "Assets" / "Scenes" / "Boot.tscn")
        self.git("commit", "-qam", "a test")
        self.expect(*(("builder", "copy", command, "C5") for command in ("git checkout main -- .", "git restore -s main tests")))
        self.expect(*(("builder", "copy", command, "through") for command in (
            "git checkout main -- Assets/Sim", "git restore -s main Assets", "git checkout main Assets/Sim/World.cs")))


class BrokenPartsTests(ShellCase):
    """Without the file guard no agent writes a file by a command, and without the reader none runs one that does more than look. The person
    goes on."""

    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        for folder in ("hooks", "tools"):
            shutil.copytree(REPO / folder, self.home / folder, ignore=shutil.ignore_patterns("__pycache__"))

    def codes(self):
        """The exit codes for the builder, qa, qa that starts a tool, the person, and qa that only looks. said: what the second is told."""
        ran = [subprocess.run([sys.executable, str(self.home / "hooks" / "shell_guard.py")], input=json.dumps(self.payload(command, who, "copy")),
                              encoding="utf-8", errors="replace", capture_output=True, env=self.env, timeout=60)
               for who, command in (("builder", "rm -rf tests"), ("qa", "rm -rf tests"), ("qa", "python tools/ticket.py list | tee x"),
                                    ("person", "rm -rf tests"), ("qa", "git status --short"))]
        self.said = ran[1].stderr
        return [one.returncode for one in ran]

    def test_a_part_that_is_missing_or_broken(self):
        for part, wanted in (("hooks/shell_words.py", [2, 2, 2, 0, 0]), ("hooks/protect_tests.py", [2, 2, 2, 0, 0]),
                             ("tools/factory_common.py", [2, 0, 0, 0, 0])):  # without this one the file guard still judges
            sound = (self.home / part).read_bytes()
            for text in ("raise RuntimeError('broken')\n", "import sys\nsys.exit(0)\n", None):
                with self.subTest(part=part, text=text):
                    (self.home / part).unlink()
                    if text:
                        (self.home / part).write_text(text)
                    got = self.codes()
                    (self.home / part).write_bytes(sound)
                    self.assertEqual(got, wanted)
                    if got[1]:
                        self.assertRegex(self.said, part + r", which .+ does not work \(\w+\)\. So no agent may run .+ Stop and say so\.")


class LimitTests(ShellCase):
    """However long or deep a command is: it is read in a limited time, and what cannot be read stops the builder alone."""
    LONG = {
        "a long word": "echo " + "x" * 200000, "many commands": "echo x > Assets/Sim/a.cs;" * 8000,
        "many words": "touch " + "Assets/Sim/a.cs " * 12000,
        "((": "(" * 1000 + "ls > x" + ")" * 1000, "( (": "( " * 1000 + "ls > x" + ")" * 1000, "$(": "echo " + "$(" * 1000 + "ls > x" + ")" * 1000,
        "`": "echo " + "`" * 1001, "braces": "{ " * 1000 + "ls; " + "}; " * 1000,
        "if": "if true; then " * 1000 + "ls; " + "fi; " * 1000, "eval": "eval " * 5000 + "ls > x", "${": "echo " + "${a:-" * 1000 + "}" * 1000,
        "[[": "[[ " * 9000,
        "quotes": "\"" * 100001, "backslashes": "\\\n" * 100000 + "ls > x", "here": "cat <<A\n" * 5000,
        "a here-document": "cat > x <<'E'\n" + "x\n" * 95000 + "E\n",
        "{a,b}": "echo x > " + "{a,b}" * 40, "{1..}": "touch " + "{1..99999}" * 3,
        "a text that grows": "x=abcdefgh; " + "x=$x$x$x$x$x$x$x$x; " * 60 + "echo $x > $x",
        "loops in loops": "".join("for a%d in 1a 2a 3a 4a 5a 6a 7a 8a 9a; do " % i for i in range(9)) + "echo x > $a1$a2$a3; " + "done; " * 9,
        "many ways": "".join("if [ $a ]; then x%d=1; else x%d=2; fi; " % (i, i) for i in range(400)) + "echo x > $x1$x2$x3",
        "* everywhere": "rm " + "*/" * 60 + "x",
        "it calls itself": "f() { f; f; f; f; }; f; g() { g | g & }; g", "case": "case x in " * 800, "find": "find / -name '*x*y*z*' -exec rm {} \\;",
        "a long Python program": "python - <<'E'\n" + "x = [open(str(i), 'w') for i in range(9)]\n" * 4000 + "E\n",
        "a deep Python program": "python -c '" + "(" * 5000 + "'",
        "Python that goes on": "python -c 'def f(n):\n  while True:\n    for i in range(10**9):\n      f(n + 1); open(\"a%d\" % i, \"w\")\nf(0)'",
        "a long program of node": "node -e \"" + "const a = require(`fs`).readFileSync('x' + 'y'); " * 3500 + "\"",
        "xargs": "seq 1 9 | " + "xargs " * 9000 + "rm",
        "[": "echo " + "[" * 100000, "{a,": "echo " + "{a," * 60000, "folders": "mkdir -p " + "a/" * 90000,
        "ed": "ed -s x <<'E'\n" + "\n" * 150000 + "E\n",
        "a text put into itself": "x=" + "a" * 90000 + "; y=${x//a/$x}; echo > $y", "sets": "x=a; echo > ${x//" + "[a]" * 60000 + "/b}",
        "words": "printf '%s\\n' " + "a " * 90000 + "| xargs rm", "names": "echo | tee " + "a " * 90000,
        "options": "python " + "-W a " * 38000 + "-c 1", "more options": "env " + "-C a " * 38000 + "ls > x",
    }
    LONG_POWER = {
        "brackets": "(" * 1000 + "ls > x" + ")" * 1000, "blocks": "& { " * 1000 + "ls > x " + "} " * 1000, "$(": "\"" + "$(\"" * 500 + "x",
        "quotes": "'" * 100001,
        "a here-string": "Set-Content x @'\n" + "x\n" * 95000 + "'@", "many commands": "Set-Content Assets/Sim/a.cs x;" * 6000,
        "if": "if ($a) { " * 500 + "} " * 500,
        "lists": "$a = 1" + ", 'x'" * 30000, "many ways": "if ($a) { $x = 1 } else { $x = 2 };" * 3000, "iex": "iex '" + "iex " * 9000 + "'",
        "notes": "irm /api/run -Method Post;" + "git x -m @'\n" * 8000,
        "types": "$a = " + "[]" * 90000, "${": "${" * 90000, "sets": "Clear-Content '" + "[" * 5000 + "'",
    }

    def test_an_option_whose_value_is_missing_is_no_riddle(self):
        """The program would say what is wrong with it. That is no reason to call the command unreadable."""
        for command in ("dotnet run --file", "patch -o", "patch --output=", "xargs --arg-file", "tar x --strip-components", "unzip a -d",
                        "git blame --output", "git stash push -m", "git clean -f -e", "git commit -F", "claude --setting-sources", "sort -o",
                        "sed -i -e", "find . -exec", "curl -o", "tee --", "install -t", "python -c", "bash -c", "env -u", "cd --", "dd of="):
            with self.subTest(command=command):
                self.assertEqual(shell_words.read(command, "bash", str(self.out)).trouble, [])

    def test_a_command_is_read_in_a_limited_time(self):
        for where, table in (("copy", self.LONG), ("powershell", self.LONG_POWER)):
            for name, command in table.items():
                with self.subTest(shell=where, name=name):
                    begun = time.process_time()
                    self.run_it("builder", where, command)
                    self.assertLess(time.process_time() - begun, 8)  # 2 s for the reading, 1.5 s for the files, and a slow machine
        begun = time.process_time()  # one who may commit: the message is searched for a line Studio-Role
        self.assertEqual(self.run_it("helper", "studio", "git commit -F - <<'E'\n" + "\n" * 60000 + "E\n")[0], "through")
        self.assertLess(time.process_time() - begun, 8)

    def test_loops_in_loops_are_read_to_their_end(self):
        """When most of the time is gone, five names and a mark stand for all others. So what only looks is not refused, and what comes behind
        the loops is seen."""
        found = shell_words.read("for a in {a..z}{a..z}; do for b in {a..z}; do t=$(readlink $a$b); case $t in *Boot*) echo $a $t;; esac; done; done"
                                 "; echo x > a.cs", "bash", str(self.out), 0.3)
        self.assertEqual((found.trouble, [write.path.rpartition("/")[2] for write in found.writes]), ([], ["a.cs"]))

    def test_more_files_than_can_be_looked_at_and_one_that_cannot_be_judged(self):
        """The builder is told which of the two it was. What nobody can judge no agent writes; too many files stop the builder alone."""
        for command in ("mv Assets/Sim Old", "rm a.uid b.uid c.uid d.uid e.uid", "git checkout -- Assets/Sim/World.cs a.uid b.uid c.uid d.uid"):
            with self.subTest(command=command), mock.patch.object(shell_guard, "FILES", 3):
                got, said = self.run_it("builder", "copy", command)
                self.assertEqual(got, "C5")
                self.assertIn("more files than can be looked at", said)
        with mock.patch.object(shell_guard, "FILES", 3):
            self.assertEqual([self.run_it(who, "game", "mv Assets/Sim Old")[0] for who in ("qa", "person")], ["through"] * 2)
        for fault in (ValueError("a fault"), SystemExit(0)):
            with self.subTest(fault=fault), mock.patch.object(protect_tests, "decide", side_effect=fault):
                got, said = self.run_it("builder", "copy", "echo x > Assets/Sim/a.cs")
                self.assertEqual(got, "C5")
                self.assertIn("could not be judged", said)
                self.assertEqual([self.run_it(who, "copy", "echo x > Assets/Sim/a.cs")[0] for who in ("qa", "helper", "person")],
                                 ["C5", "C5", "through"])

    def test_many_files_of_one_kind_are_judged_at_once(self):
        """1,200 files in one folder, once each or twice. The one with a name of its own is judged for itself."""
        art, away = self.copy / "Assets" / "Art", self.out / "art"
        for folder in (art, away):
            (folder / "new").mkdir(parents=True)
            for i in range(1200):
                (folder / ("tile_%04d.json" % i)).touch()
        for command in ("for f in Assets/Art/*.json; do mv \"$f\" \"${f%.json}_old.json\"; done", "rm Assets/Art/*.json",
                        "ls Assets/Art | while read -r f; do mv \"Assets/Art/$f\" \"Assets/Art/n_$f\"; done",
                        "i=0; for f in Assets/Art/*.json; do i=$((i+1)); mv \"$f\" \"Assets/Art/t$i.json\"; done",
                        "for f in %s/*.json; do cp $f %s/new/$(basename $f); done" % ((away.as_posix(),) * 2)):
            with self.subTest(command=command):
                self.assertEqual(self.run_it("builder", "copy", command)[0], "through")
        (self.copy / "a.json").touch()
        for command in ("touch a.json b.json game.json", "rm *.json", "cp a.json b.json tests/", "touch A.md CLAUDE.md"):
            with self.subTest(command=command):
                self.assertIn(self.run_it("builder", "copy", command)[0], ("C3", "C5"))

    def test_what_nobody_can_read_stops_the_builder_alone(self):
        for where, command in (("copy", "echo 'no end"), ("copy", "echo x > README.md )"), ("copy", "( " * 1000 + "ls > x" + ")" * 1000),
                               ("copy", "if true; then ls > x"),
                               ("copy", "for f in"), ("copy", "cat <(ls"), ("copy", "echo ${x"), ("powershell", "if ($x) { ls > x"),
                               ("powershell", "\"no end")):
            with self.subTest(command=command[:40]):
                got, said = self.run_it("builder", where, command)
                self.assertEqual(got, "C5")
                self.assertIn("could not be read", said)
                self.assertEqual([self.run_it(who, where, command)[0] for who in ("qa", "producer", "person")], ["through"] * 3)
        for who, wanted in (("qa", "C16"), ("helper", "C16"), ("person", "through")):
            self.assertEqual(self.run_it(who, "studio", "python tools/ticket.py list 'no end")[0], wanted)
        # what was read before the fault still counts
        self.assertEqual(self.run_it("qa", "game", "rm Assets/Scenes/Boot.tscn; echo 'no end")[0], "C24")
        self.assertEqual(self.run_it("qa", "copy", "echo x > Assets/Sim/a.cs )")[0], "C5")

    def test_what_stands_behind_a_part_that_nobody_can_follow_is_read(self):
        def broken(reader, call):
            reader.inside, reader.guess = "it", True
            raise ValueError("a fault in this file")
        for part in ("touch {1..9}{a..z}{a..z}{a..z}", "eval " * 20 + "ls", "echo a | nl && (nl b; ls) > {out}/a.txt"):
            with self.subTest(part=part), mock.patch.dict(shell_words.PROGRAMS, {"nl": broken}):
                for who, where, behind, wanted in (
                        ("builder", "copy", "echo x > Assets/Sim/a.cs", "C5"), ("qa", "game", "echo x > Assets/Sim/a.cs", "through"),
                        ("qa", "game", "rm project.godot", "C24"), ("person", "game", "rm project.godot", "C24"),
                        ("qa", "studio", "python tools/ticket.py list", "C16"), ("qa", "studio", "git add log", "C12")):
                    self.assertEqual(self.run_it(who, where, self.fill(part.replace("{1..9}", "{{1..9}}").replace("{a..z}", "{{a..z}}")
                                                                       + "\n" + behind))[0], wanted, (who, behind))


class WindowsPathTests(unittest.TestCase):
    """How paths are read on Windows: by Git Bash, by PowerShell and by cmd."""
    CASES = [
        ("bash", "echo x > /c/games/pong/a.cs", ["C:/games/pong/a.cs"]), ("bash", "echo x > 'C:\\games\\pong\\a.cs'", ["C:/games/pong/a.cs"]),
        ("bash", "echo x > \"C:/games/a b.cs\"; rm tests\\\\a.cs", ["C:/games/a b.cs", "C:/studio/tests/a.cs"]),
        ("bash", "cd /d/x && echo x > a", ["D:/x/a"]),
        ("bash", "cp 'src\\a.cs' 'games\\b.cs'; mv \"a\\b\" c", ["C:/studio/games/b.cs", "C:/studio/a/b", "C:/studio/c"]),
        ("bash", "ls > nul; dir 2>NUL; echo x > /dev/null", []),
        ("bash", "cmd //c \"del tests\\a.cs\"; cmd /c 'copy a.cs tests\\b.cs'", ["C:/studio/tests/a.cs", "C:/studio/tests/b.cs"]),
        ("bash", "powershell.exe -NoProfile -Command \"Remove-Item 'C:\\games\\a.cs'\"", ["C:/games/a.cs"]),
        ("bash", "Python.exe -c \"open(r'C:\\x\\a.cs', 'w')\"", ["C:/x/a.cs"]),
        ("powershell", "Set-Content C:\\games\\a.cs x; 'x' > .\\b.cs; ni c\\d.cs", ["C:/games/a.cs", "C:/studio/b.cs", "C:/studio/c/d.cs"]),
        ("powershell", "cd C:\\games && del a.cs && Set-Location ..\\x && rd y", ["C:/games/a.cs", "C:/x/y"]),
        ("powershell", "[IO.File]::Delete('C:\\x\\a.cs')", ["C:/x/a.cs"]),
        ("powershell", "cmd /c \"echo x > tests\\a.cs & move b.cs c.cs\"", ["C:/studio/tests/a.cs", "C:/studio/b.cs", "C:/studio/c.cs"]),
        ("powershell", "robocopy src tests /mir; ren a.cs b.cs", ["C:/studio/tests", "C:/studio/a.cs", "C:/studio/b.cs"]),
        ("bash", "cmd //c del \"C:\\a b\\x.cs\"; cmd //c rd //s //q Assets\\\\Old", ["C:/a b/x.cs", "C:/studio/Assets/Old"]),
    ]

    def test_paths_of_windows(self):
        with mock.patch.object(shell_words, "WINDOWS", True):
            for shell, command, wanted in self.CASES:
                with self.subTest(command=command):
                    reader = shell_words.read(command, shell, "C:\\studio")
                    self.assertEqual((list(dict.fromkeys(w.path for w in reader.writes)), reader.trouble), (wanted, []))

    def test_the_folder_of_the_game_that_a_tool_is_started_for(self):
        with mock.patch.object(shell_words, "WINDOWS", True), mock.patch.object(shell_words.Programs, "tool", lambda _, text, world: (
                "ticket" if text.endswith("ticket.py") else None)):
            for shell, folder in (("bash", "games/pong"), ("bash", "/c/studio/games/pong"), ("bash", "'games\\pong'"), ("powershell", ".\\games\\pong"),
                                  ("powershell", "C:\\studio\\games\\pong"), ("powershell", "'C:/studio/games/pong'")):
                with self.subTest(shell=shell, folder=folder):
                    reader = shell_words.read("py -3 tools/ticket.py move --project-dir %s T-0001 qa" % folder, shell, "C:\\studio")
                    self.assertEqual(reader.tickets, [("C:/studio/games/pong", "T-0001")])


if __name__ == "__main__":
    unittest.main()
