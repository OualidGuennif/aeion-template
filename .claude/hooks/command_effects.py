# Spec: knowledge/policies/security.md
"""What a command does to a secret file: one table of programs, and one function that reads it.

guard-bash.py asks verdict() before a command runs. To teach the guard a program, add its line to TABLE:

    program[,program] [words or options that select the line] | operands | options | the folders it enters

Operands, in order; the one with a * takes the rest:
    read      the content is printed, copied or sent        write     the file or its rights are changed
    into      a file is written there, or a copy put in it  delete    the file goes
    move      the file goes, its content stays elsewhere    run       the file is run
    name      only its name, size or presence is used       load      the program uses it itself and shows nothing
    text      a pattern or a message: no file, ever         code      a program of its own, which may open any file
    value     anything else                                 fed       a list of files, `-` for the ones a pipe names
Options, as `effect: -a --long; effect: -b`: those that take a value, with what it is. A ! after one says it stands for the
operand without a *, a = that its value is always attached. Besides the effects: @read (a file after an @), folder (the
operands are read from there), skip (a path left out, with all under it; skip* for all the words that follow), skipname (a
file left out by its last part), skipdir (a folder left out), skipfrom (a file of skips), again (kept in spite of them), only
(the others are left out), glob (ripgrep's), and follow (no value: linked folders are entered).
Folders: `always`, or the options that make the program act on everything under an operand; `.` when it takes the
current folder without one. A line with selecting words adds its options to those of the plain line; an empty last
column means the same folders as there. The page knowledge/policies/security.md says what the table cannot see.
"""
import fnmatch
import functools
import glob
import itertools
import os
import re
import subprocess
import time
from pathlib import Path
from typing import NamedTuple
from foreign_repo import toplevel
from line_values import ASSIGNED, NAMED, Values, as_got, as_line, for_script, said
from project_files import SKIPPED, TOP_SKIPPED
from secret_names import (EXAMPLES, HOME_FOLDERS, INSTALLED, WALK_LIMIT, Limit, account_file, brace_variants, glob_secret,
                          is_secret, joined_stores, named_secrets, named_stores, real_folder, real_path, secret_name, secret_store, secret_under,
                          shell_pattern)
from shell_commands import (GIT_VALUE_FLAGS, GLUED, MARK, QUOTED_GLOB, SHELLS, base_name, directories, fed_commands, group_variants, place_of,
                            program, shell_words, simple_commands, split_once, unmarked, with_text_marked, without_code_accessors,
                            without_words, without_written_text)
from substitutions import FIRST_MARK, without_inert_heredocs

TABLE = r"""
cat,tac,rev,less,more,most,zcat,bzcat,xzcat,zless,md5,md5sum,sha1sum,sha256sum,sha512sum,shasum,b2sum,cksum,sum | read* | value: -a |
nl,fold,fmt,pr,expand,unexpand,paste,column,ptx,tsort,shuf | read* | value: -w -d; into: --output |
bat,batcat | read* | value: -l --language --theme --style -H --highlight-line -r --line-range --paging --color --wrap --tabs |
head,tail | read* | value: -n --lines -c --bytes --pid |
cut | read* | value: -b -c -d -f --bytes --characters --delimiter --fields --output-delimiter |
sort | read* | value: -k --key -t --field-separator -S --buffer-size -T --temporary-directory --parallel; into: -o --output; code: --compress-program |
uniq | read into | value: -f -s -w |
tr,colrm,numfmt | value* | |
od,hexdump,hd,strings | read* | value: -A -j -N -S -t -w -n -e -s |
xxd | read into | value: -c -g -l -s -o -n |
base64,base32,basenc | read* | read: -i=; value: -w --wrap -b; into: -o --output |
uuencode | read value | |
iconv | read* | value: -f -t --from-code --to-code; into: -o --output |
comm,cmp,join,look,diff3 | read* | value: -t -j -1 -2 -e -a -v -n -i |
diff,sdiff,colordiff | read* | value: -U -C -W --label; skip: -x --exclude; into: -o | -r --recursive
split | read value | value: -l -b -n -a -C --lines --bytes --number; code: --filter |
csplit | read value* | value: -f -n -b --prefix --digits |
wc,ls,stat,file,test,[,[[,du,df,realpath,readlink,basename,dirname,tree,exa,eza,lsd,mdls,getfacl,lsattr | name* | |
grep,egrep,fgrep,zgrep | text read* | text: -e! --regexp!; read: -f! --file! --exclude-from; value: -A -B -C -D -d -m --after-context --before-context --context --devices --directories --label --max-count --binary-files --group-separator; skipname: --exclude; skipdir: --exclude-dir; only: --include; follow: -R --dereference-recursive | . -r -R --recursive --dereference-recursive -d=recurse --directories=recurse
ack,ack-grep,ag | text read* | value: -A -B -C -m -G --ignore; follow: --follow | . always
rg | text read* | text: -e! --regexp!; read: -f! --file!; glob: -g --glob --iglob; code: --pre --hostname-bin; follow: -L --follow; value: -A -B -C -E -M -T -d -j -m -r -t --after-context --before-context --context --color --colors --context-separator --dfa-size-limit --encoding --engine --field-context-separator --field-match-separator --hyperlink-format --ignore-file --max-columns --max-count --max-depth --max-filesize --path-separator --pre-glob --regex-size-limit --replace --sort --sortr --threads --type --type-add --type-clear --type-not |
jq,gojq,yq | text read* | read: -f! --from-file!; value+value: --arg --argjson; value+read: --slurpfile --rawfile; value: --indent |
sed | code read* | code: -e! --expression!; run: -f! --file!; value: -l |
sed -i/--in-place | code write* | value: -i= --in-place= |
awk,gawk,mawk,nawk | code read* | run: -f! --file!; value: -F -v --assign --field-separator |
perl,ruby | run read* | code: -e! -E!; value: -i= -I -M= -0= |
perl,ruby -i | run write* | value: -i= |
python,python3,node,deno,bun,tsx,ts-node,php,lua,swift,osascript,pypy3 | run read* | code: -c! -e! -p! -r! --eval! --print!; value: -m! -W -X; load: --env-file --env-file-if-exists; run: --require --import --loader |
python,python3 -m=zipfile/-m=tarfile -c/--create | into read* | value: -m | always
python,python3 -m=http.server/-m=SimpleHTTPServer | value* | folder: -d --directory; value: -b --bind -p | . always
php -S | run | folder: -t; value: -S | . always
npx,bunx,pnpx serve/http-server/live-server | read* | value: -l -p -a --listen --port | . always
serve,http-server,live-server | read* | value: -l -p -a --listen --port | . always
source,. | run read* | |
sh,bash,zsh,dash,ksh,fish | run code* | run: --rcfile --init-file; value: -o -O |
openssl | value* | read: -in -inkey; into: -out -keyout; load: -key -CAkey -cert -CAfile -pass |
gzip,bzip2,xz,lzma,gunzip,bunzip2,unxz,compress | move* | value: -S --suffix | -r --recursive
gzip,bzip2,xz,lzma -c/-k/-l/-t/--stdout/--keep/--list/--test | read* | |
zstd | read* | into: -o; value: -D | -r
tar,bsdtar | value* | read: -f --file; folder: -C --directory; code: -I --use-compress-program --to-command; fed: -T --files-from; value: -b -s --transform --strip-components |
tar,bsdtar -c/-r/-u/-A/--create/--append/--update | read* | into: -f --file; skip: --exclude; skipfrom: -X --exclude-from; follow: -h --dereference | always
tar,bsdtar -O/--to-stdout | read* | |
zip | into read* | skip*: -x --exclude; only*: -i --include; code: -TT --unzip-command; value: -b -n -P -t; fed: -@= | -r -R --recurse-paths
jar -c/-u/--create/--update | read* | into: -f --file; folder: -C | always
7z,7za,7zz a/u | into read* | | always
cpio,pax | value* | fed: -o= -p= -w= --create= |
pax -w | read* | fed: -w=; into: -f | always
pax -r -w | read* into | fed: -w= | always
unzip,unrar | name* | value: -d -x |
unzip,unrar -p/-c | read* | |
cp | read* into | into: -t! --target-directory!; value: -S --suffix; follow: -L --dereference | -r -R -a --recursive --archive
ditto | read* into | | always
install | read* into | into: -t! --target-directory!; value: -m --mode -o --owner -g --group -S |
install -d/--directory | value* | |
ln | read* into | into: -t! --target-directory!; value: -S |
mv | move* into | into: -t! --target-directory!; value: -S --suffix | always
rsync | read* into | skip: --exclude; skipfrom: --exclude-from; again: --include --filter -f; code: -e --rsh --rsync-path; load: --password-file; fed: --files-from; into: --log-file; value: -M --chmod --chown --bwlimit --port --timeout --info --out-format --backup-dir --suffix --partial-dir --compare-dest --link-dest --max-size --min-size -T --temp-dir; follow: -L --copy-links | -r -a --recursive --archive
rsync --delete/--del/--delete-before/--delete-during/--delete-after/--delete-delay/--delete-excluded | read* delete | |
rsync --remove-source-files | move* into | |
scp | read* into | load: -i -F; code: -S -J -o; value: -P -l -c | -r
rclone copy/sync/copyto/move | read* into | skip: --exclude; value: --include | always
aws s3 cp/mv | read into | skip: --exclude; again: --include; value: --profile --region | --recursive
aws s3 sync | read into | skip: --exclude; again: --include; value: --profile --region | always
gsutil cp/mv/rsync | read* into | value: -x | -r -R
docker,podman cp | read into | | always
kubectl cp | read into | value: -n --namespace -c --container | always
curl | value* | read: -T --upload-file -K --config; @read: -d --data --data-binary --data-urlencode --data-ascii -F --form --json -H --header; into: -o --output -D --dump-header -c --cookie-jar; load: -E --cert --key --cacert -b --cookie; value: -X -u -A -e -m -w |
wget | value* | read: --post-file --body-file -i --input-file; into: -O --output-document -o -a; load: --certificate --private-key |
gh gist create | read* | value: -d --desc -f --filename |
gh release create/upload | value read* | text: -n --notes -t --title; read: -F --notes-file; value: -R --repo --target |
gh issue/pr | value* | text: -b --body -t --title -S --search; read: -F --body-file; value: -l --label -a --assignee -B --base -H --head -R --repo -r --reviewer -m --milestone -p --project --json -q --jq -T |
gh api | value* | @read: -F --field; read: --input; value: -f --raw-field -H --header -q --jq -t --template -X --method |
gh secret/variable set | value* | read: -f --env-file; value: -b --body -R --repo |
git commit | value* | text: -m --message --author --date --trailer; read: -F --file -t --template; value: -C -c --reuse-message --fixup --squash --cleanup |
git notes | value* | text: -m --message; read: -F --file |
git config | value* | read: -f --file |
git archive | name* | read: --add-file; into: -o --output |
git tag | value* | text: -m --message; read: -F --file; value: -u --sort --format |
git log | name* | text: --grep -S -G --author --committer --format= --pretty= --since --until --after --before; value: -n --max-count -L --skip --date= |
git log -p/-u/--patch/-L | read* | |
git diff,show,blame,annotate,cat-file,difftool,format-patch | read* | text: -S -G --format= --pretty=; into: --output |
git grep | text read* | text: -e!; read: -f!; code: -O= --open-files-in-pager=; value: -A -B -C -m --after-context --before-context --context --max-count --max-depth --threads |
git grep --no-index/--no-exclude-standard | text read* | | . always
git hash-object | read* | |
git add | read* | value: --chmod --pathspec-from-file |
git clean | delete* | skip: -e --exclude |
git stash | value* | text: -m --message |
git worktree remove | delete* | | always
git worktree | value* | |
git status,ls-files,ls-tree,check-ignore,check-attr,rev-parse,branch,fetch,reset,update-index | name* | |
git rm | delete* | |
git rm --cached | name* | |
git mv | move* into | |
git checkout,restore | write* | value: -b -B -s --source --orphan |
rm,srm,unlink,trash,trash-put,rmtrash | delete* | | -r -R --recursive
shred | delete* | value: -n --iterations -s --size |
chmod,chown,chgrp,chflags | value write* | write: --reference | -R --recursive
xattr,setfacl | value* | |
touch,tee,sponge | write* | value: -d --date -t -r --reference |
truncate | write* | value: -s --size -r --reference |
dd | value* | read: if; into: of |
patch | write read | read: -i --input; into: -o --output; value: -p -d --directory |
ed,ex,vi,view,vim,nvim,nano,pico,emacs,micro,code,subl,open,xdg-open | read* | code: -c --cmd; value: -a |
cd,pushd,popd,mkdir,rmdir,true,false,:,sleep,exit,set,wait,date,which,type,uname,id,whoami,hostname,seq | value* | |
echo,print | text* | |
printf | text* | value: -v |
pwd,mktemp | value* | value: -p --tmpdir= --suffix |
find | code* | |
fd,fdfind | text name* | value: -t --type -e --extension -E --exclude -d --max-depth -S --size -c --color -j --threads --changed-within --changed-before |
qlmanage,mdimport,plutil | read* | into: -o; value: -convert -extract |
textutil | read* | into: -output; value: -convert -format -encoding |
sips | read* | into: -o --out; value: -g -s |
say | value* | read: -f --input-file; into: -o --output-file; value: -v -r |
hdiutil create | into | read: -srcfolder; value: -volname -fs -format -size | always
defaults read/export | read* | |
defaults write/delete/import | write value* | |
"""

READS = {"read", "run"}
CHANGES = {"write", "into", "delete", "move"}
FLAGS = {"follow"}
# Folders a build or an install fills again; `env` and `vendor` may be a person's own work, `.terraform` holds a state.
REBUILT = (SKIPPED | TOP_SKIPPED | {".turbo", ".nuxt", ".svelte-kit", ".parcel-cache", ".ruff_cache"}) - {
    ".git", ".aeion", ".terraform", "vendor", "env"}
TEMPORARY = ("/tmp", "/var/tmp", "/private/tmp", "/private/var/tmp")
# What stands for a part of a path that only running the line could tell, and for a list that is too long to check or cannot be read.
UNKNOWN, LARGE = "\0", "\0large"
# The name that bash gives to a <( ).
PIPE = "/dev/fd/63"
MAX_PATH, MAX_VALUES = 4096, 256
# Programs that turn the text they are fed into names or commands.
FED_NAMES = {"xargs", "parallel", "read", "mapfile", "readarray", "eval", "source", "."} | SHELLS
REMOTE = {"ssh", "docker", "podman", "docker-compose", "kubectl", "chroot"}
VARIABLE = re.compile("(" + MARK.pattern.replace("([", "(?:[") + r"|\$\{[^{}]*\}|\$\w+|\$[@*]|\{\})")
PARAMETER = re.compile(r"\$\{?(\w+|[@*])(?:\[[@*]\])?(?:(:?[-=+?]|%/)([^{}]*))?\}?")
# A jq filter that only walks to a value opens and prints nothing else.
JQ_PATH = re.compile(r'\s*(?:\.|(?:\.[A-Za-z_]\w*|\."[^"]*"|\.?\[(?:\d+|"[^"]*")?\])+)\s*')
TOKEN_SPLIT = r"[\s'\"=;&|<>()`]+"
ADVICE = ("Secrets are never read or printed (to find where a name is mentioned, make it the search pattern: grep -rn '<name>' "
          "<folder>; to size or list hidden folders, name them instead of a glob).")
SEARCHES = ("in a git repository, search with git grep, or rg without -u/--no-ignore: both skip ignored files such as .env")
WAY_OUT = {"grep": SEARCHES, "egrep": SEARCHES, "fgrep": SEARCHES, "ack": SEARCHES, "ag": SEARCHES, "rg": SEARCHES + ", or leave it "
           "out with -g '!{0}'", "git": SEARCHES, "tar": "leave it out with --exclude={0}", "rsync": "leave it out with --exclude={0}",
           "zip": "leave it out with -x '*{0}'"}


class Row(NamedTuple):
    needs: tuple      # what selects the line: each a set of words, or of options
    operands: tuple
    options: dict     # option -> (the effect of each value, always attached, stands for the operand without a *)
    under: frozenset


@functools.lru_cache(maxsize=None)
def row_of(line):
    """A line of the table as a Row."""
    head, operands, options, under = (cell.strip() for cell in line.split("|"))
    found = {}
    for group in filter(None, options.split(";")):
        effect, _, names = group.partition(":")
        for name in names.split():
            found[name.rstrip("!=")] = (tuple(effect.strip().split("+")), name.endswith("="), name.endswith("!"))
    return Row(tuple(frozenset(re.split("[/,]", need)) for need in head.split()[1:]), tuple(operands.split()), found, frozenset(under.split()))


LINES = {}
for table_line in TABLE.strip().splitlines():
    for table_name in table_line.split(" ", 1)[0].split(","):
        LINES.setdefault(table_name, []).append(table_line)


def lines_of(name):
    """The lines of a program; Homebrew's gcat is cat, and python3.14 is python3."""
    return LINES.get(name) or LINES.get(re.sub(r"(?<=\d)\.\d+$", "", name)) or (LINES.get(name[1:]) if name.startswith("g") else None) or []


def arguments(row, args, cluster=False):
    """(effect, word, option) for each argument of a command, as getopt reads them, and the options given. With cluster,
    the first word is one of tar's: letters without a dash, whose values follow in their order."""
    uses, operands, given, fixed, i = [], [], set(), True, 0

    def value(option, attached, i):
        nonlocal fixed
        effects, only_attached, replaces = row.options[option]
        given.add(option)
        fixed = fixed and not replaces
        for effect in effects:
            if effect in FLAGS or only_attached and (attached is None or effect == "fed") or effect == "fed" and attached is None and i == len(args):
                uses.append((effect, "", option))
            elif effect.endswith("*"):
                while i < len(args) and not args[i].startswith("-"):
                    uses.append((effect[:-1], args[i], option))
                    i += 1
            elif attached is not None or i < len(args):
                word, i = (attached, i) if attached is not None else (args[i], i + 1)
                given.add(f"{option}={word}")
                uses.append((effect, word, option))
            attached = None
        return i

    known = {option for option in (*row.options, *row.under) if option.startswith("--") and "=" not in option}
    while i < len(args):
        word, first = args[i], i == 0
        i += 1
        name, equals, attached = word.partition("=")
        if word == "--":
            operands += args[i:]
            break
        if cluster and first and not word.startswith("-"):
            for letter in word:
                given.add("-" + letter)
                i = value("-" + letter, None, i) if "-" + letter in row.options else i
        elif word in row.options:
            i = value(word, None, i)
        elif equals and name in row.options:
            i = value(name, attached, i)
        elif not word.startswith("-") or word == "-":
            operands.append(word)
        elif word.startswith("--"):
            # GNU programs take any unique prefix of a long option (--recur is --recursive).
            full = [option for option in known if option.startswith(name)] if len(name) > 3 else []
            name = full[0] if len(full) == 1 or name in full else name
            given.update((word, name, f"{name}={attached}"))
            if name in row.options:
                i = value(name, attached if equals else None, i)
        else:
            given.add(word)
            for j, letter in enumerate(word[1:], 2):
                given.add("-" + letter)
                if "-" + letter in row.options and row.options["-" + letter][0][0] not in FLAGS:
                    i = value("-" + letter, word[j:] or None, i)
                    break
                if "-" + letter in row.options:
                    value("-" + letter, None, i)
    cell = row.operands if fixed else tuple(e for e in row.operands if e.endswith("*"))
    star = next((k for k, effect in enumerate(cell) if effect.endswith("*")), None)
    if star is None:
        uses += [(effect, word, "") for effect, word in zip(cell, operands)]
    else:
        tail = cell[star + 1:] if len(operands) > len(cell) - 1 else ()
        middle = operands[star:len(operands) - len(tail)]
        uses += [(effect, word, "") for effect, word in zip(cell[:star], operands)]
        uses += [(cell[star][:-1], word, "") for word in middle]
        uses += [(effect, word, "") for effect, word in zip(tail, operands[len(operands) - len(tail):])]
    return uses, given, operands


def subcommand(words):
    """git's words from its subcommand on."""
    rest = list(words[1:])
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in GIT_VALUE_FLAGS else rest[1:]
    return rest


NO_ROW = Row((), (), {}, frozenset())


def described(words):
    """(row, uses, options given) of a command, by the line of the table that says the most about it, or (None, [], set())."""
    return read_by_table(tuple(words))


@functools.lru_cache(maxsize=None)
def read_by_table(words):
    name = base_name(words[0])
    args = subcommand(words) if name == "git" else list(words[1:])
    lines = sorted((row_of(line) for line in lines_of(name)), key=lambda row: len(row.needs))
    plain = lines[0] if lines and not lines[0].needs else NO_ROW
    cluster = name.endswith(("tar", "jar"))
    uses, given, operands = arguments(plain, args, cluster)
    best = plain
    for row in lines:
        ahead = iter(operands)
        if row.needs and all(need & given if next(iter(need)).startswith("-") else next(ahead, None) in need for need in row.needs):
            # An option that selects the line takes no value there, unless the line says so.
            before = {option: taken for option, taken in best.options.items() if not any(option in need for need in row.needs)}
            best = Row(row.needs, row.operands, {**before, **row.options}, row.under or best.under)
    if best is NO_ROW:
        return None, [], set()
    if best is not plain:
        for need in best.needs:
            if not next(iter(need)).startswith("-"):
                args.remove(next(word for word in args if word in need))
        uses, given, _ = arguments(best, args, cluster)
    return best, list(dict.fromkeys(uses)), given


def quiet(given):
    """Whether a command is in the table and runs nothing it is given: neither its arguments nor what a pipe feeds it.
    By its bare name only: ./grep may be any script. An assignment can configure a program to run one
    (RIPGREP_CONFIG_PATH holding --pre), and so can git's -c; watch runs its words with sh -c."""
    words = program(given)
    if not words or words[0] not in LINES or words[0] == "rg" and os.environ.get("RIPGREP_CONFIG_PATH") or words[:2] in (
            ["git", "-c"], ["git", "--config-env"]) or any(ASSIGNED.match(w) or base_name(w) == "watch" for w in given):
        return False
    row, uses, _ = described(words)
    return row is not None and not {"code", "run"} & {effect.rstrip("*") for effect in (*row.operands, *(use[0] for use in uses))}


def quotes_inert(command):
    """Whether the shell keeps quoted text literal: no substitution, escape, comment, ANSI-C quote or here-string can
    reopen a quote, and no program may run it (one that is not in the table might)."""
    return not re.search(r"\$[({']|`|\\|#|<<|[<>]\(", command) and all(map(quiet, simple_commands(command)))


def text_words(command):
    """The words of a line that the shell surely passes as typed, and that nothing can turn into the name of a file: each as
    (the text, the word of the shell that holds it), since -S'.env' is one word."""
    if re.search(r"`|<<", command) or not split_once(command)[1]:
        return []
    parts = fed_commands(with_text_marked(command))
    # The commands of a substitution stand inside the pipe of the one that takes their value.
    linked = {index for end, part in enumerate(parts) if part.piped for index in range(min([end, *(one.start for one in part.inner)]), end + 1)}
    harmless = [not p.words or quiet(p.words) and not FED_NAMES & set(map(base_name, p.words)) for p in parts]
    found, start = [], 0
    for end in range(1, len(parts) + 1):
        if end in linked:
            continue
        safe = True
        # From the end of the pipe: what one command prints, the next ones read.
        for index in range(end - 1, start - 1, -1):
            safe = safe and harmless[index]
            words = program(parts[index].words)
            if parts[index].nested or not words or words[0] not in LINES:
                continue
            row, uses, _ = described(words)
            # What echo prints can come back as a name from a file or a substitution, wherever the line reads one.
            kept = safe and (row is None or row.operands != ("text*",) or "$(" not in command and all(harmless))
            for effect, word, option in uses:
                typed = not re.search(r"[*?\[{~$`\\]|^#", word) or f"{option}={word}" in words and not re.search(r"[~$`\\]", word)
                # A character that only quotes keep from the shell asks more: that the whole pipe runs nothing.
                text = effect == "text" and kept and (word == unmarked(word) or all(harmless[start:end])) and (
                    words[0] not in ("jq", "gojq", "yq") or JQ_PATH.fullmatch(unmarked(word)))
                if typed and (text or effect.startswith("skip") and effect != "skipfrom" or effect == "glob" and word.startswith("!")):
                    whole = next((w for w in words if w == word or w.startswith("-") and w.endswith(word)), word)
                    found.append((unmarked(word), unmarked(whole)))
        start = end
    return found


def fits(word):
    """Whether a word can name a file: no path is longer than MAX_PATH, and a glob matches a character for each it holds."""
    return len(word) <= MAX_PATH or any(c in word for c in "*?[") and len(re.sub(r"\[[^\[\]]*\]|\*+", "", word)) <= MAX_PATH


def mentioned_secrets(tokens, shell_tokens, bases, unquoted_globs):
    """The secret names a command reaches, and the words that reach them: a refusal that listed every secret
    name the guard knows, without the word at fault, left a 12-line command to guess."""
    tokens = list(filter(fits, dict.fromkeys(tokens)))
    words = {t for t in tokens if is_secret(base_name(t)) or secret_store(t)}
    names = {secret_store(t) or base_name(t) for t in words}
    # A relative word names a store from the folder it is read in, the command's own or one a cd moves to, a linked
    # folder by its target: cat config in ~/.kube.
    for base in bases:
        for t in tokens:
            path = os.path.join(os.path.expanduser(base), t)
            store = secret_store(os.path.abspath(path)) or secret_store(os.path.realpath(path))
            if store:
                names.add(store)
                words.add(t)
    # A credential store with an ordinary name is reached by its folder and its name, in one word or two.
    for store, reaching in joined_stores(tokens).items():
        names.add(store)
        words |= reaching
    # Only the shell expands braces and globs; a heredoc body fed to a program is text.
    for token, unquoted in dict.fromkeys(zip(shell_tokens, unquoted_globs)):
        if not fits(token):
            continue
        for word in (b for g in group_variants(token) for b in brace_variants(g)):
            name = base_name(word)
            if is_secret(name) or secret_store(word):
                names.add(secret_store(word) or name)
                words.add(token)
            elif any(char in word for char in "*?["):
                # A glob is judged by the secret it names wherever it expands, since a variable, a command
                # substitution or a cd can hide its directory; and by the files it expands to here. A
                # quoted pattern ('key.*') is a regex or prose the shell never expands, so only the files.
                found = (set(named_secrets(name)) | named_stores(word)) if unquoted else set()
                pattern = shell_pattern(os.path.expanduser(word))
                for base in bases:
                    matches = glob.glob(pattern if os.path.isabs(pattern) else os.path.join(glob.escape(base), pattern))
                    found |= {base_name(m) for m in matches if is_secret(base_name(m))}
                    found |= {secret_store(os.path.join(base, m)) for m in matches} - {""}
                if found:
                    names |= found
                    words.add(token)
    return sorted(names), sorted(words)


class Line:
    """One command line, followed from left to right: the folders the shell may be in, the variables it set, what each
    command lists for the next one, and what each does to the files it reaches."""

    def __init__(self, folder, until):
        self.until, self.home = until, os.path.expanduser("~")
        self.folders, self.unsure, self.made = [os.path.abspath(folder)], [], False
        self.values = {"HOME": [self.home], "TMPDIR": [os.environ.get("TMPDIR") or "/tmp"]}
        # The project, this one, and the home folder: what is in them, or holds them, never counts as temporary.
        self.projects = {os.path.realpath(toplevel(os.path.realpath(folder)) or folder), str(Path(__file__).resolve().parents[2]),
                         os.path.realpath(self.home)}
        self.temporary = {os.path.realpath(path) for path in (*TEMPORARY, *self.values["TMPDIR"],
                                                              *(os.path.join(p, ".aeion/tmp") for p in self.projects))}
        self.refused, self.asked, self.later, self.traps = [], [], [], []
        # For each substitution of the current command: what it lists, its text, and whether it stands in quotes.
        self.held = []
        # Whether a substitution takes what the current command prints.
        self.captured = False
        # Whether the quotes of the line could not be told apart, so that a brace may be text.
        self.quoted = False
        # The words that only name what is changed: none is a read of a secret.
        self.changed = []
        # Whether each command is in the table, runs no code, and reads only files whose names are known.
        self.followed = True
        # The exact text of each variable; then the commands that it changes, as their programs get them, and those of the last one.
        self.exact, self.handed, self.ahead = Values({}), [], []
        # Whether the line names a variable anywhere, once it is read.
        self.names = None
        # What the last eval assigned, which stays.
        self.evaluated = []

    # --- what a word stands for

    def expand(self, word, sure=False):
        """The strings a word may stand for, UNKNOWN in place of what only running the line could tell. What a substitution
        outside quotes gives is split and expanded again, so it is UNKNOWN too, unless the caller is `sure`."""
        found = [""]
        if word[:1] == "~":
            head, slash, rest = word.partition("/")
            word = (self.folders[0] if head == "~+" else os.path.expanduser(head)) + slash + rest
        for piece in self.pieces(word):
            if mark := MARK.fullmatch(piece):
                values, _, quoted, _ = self.held[place_of(mark)] if place_of(mark) < len(self.held) else (None, "", False, False)
                values = values if values is None or sure or quoted else [*values, UNKNOWN]
            elif piece.startswith("$("):
                values = self.nested(piece[2:-1])
            elif piece == "{}":
                values = self.values.get("{}", ["{}"])
            elif piece[:1] == "$" and len(piece) > 1:
                values = self.parameter(piece, sure)
            else:
                values = [piece]
            values = [UNKNOWN] if values is None else values
            if len(found) > 1 and len(found) * len(values) > MAX_VALUES:
                values = [UNKNOWN]
            found = [before + after for before in found for after in values]
        return [text if len(text) <= MAX_PATH else UNKNOWN for text in found]

    @staticmethod
    def pieces(word):
        """The word cut around its variables and its substitutions."""
        while word:
            start = next((found.start() for found in re.finditer(r"\$\(", word) if not MARK.match(word, found.start())), len(word))
            yield from filter(None, VARIABLE.split(word[:start]))
            if start == len(word):
                return
            depth, end = 0, len(word)
            for match in re.finditer(r"[()]", word[start:]):
                depth += 1 if match[0] == "(" else -1
                if not depth:
                    end = start + match.end()
                    break
            yield word[start:end]
            word = word[end:]

    def parameter(self, piece, sure):
        name, operator, word = PARAMETER.match(piece).groups() if PARAMETER.fullmatch(piece) else ("", "", "")
        values = self.folders if name == "PWD" else self.values.get(name)
        if operator == "%/" and values:
            return [value.rstrip("/") for value in values]
        if operator and operator[-1] in "-=+" and (values is None or operator[-1] == "+"):
            return self.expand(word, sure)
        return values

    def assign(self, name, values):
        self.values = {**self.values, name: values}

    def places(self, text, folders):
        """The paths a string names from each folder the shell may be in; a glob as the files it expands to."""
        texts = brace_variants(text)
        for text, folder in itertools.product(texts, folders):
            path = os.path.join(folder, unmarked(text))
            if UNKNOWN not in path and any(char in text for char in "*?[") and not os.path.lexists(path):
                literal = re.sub("[\ue000-\ue07f]", lambda char: glob.escape(unmarked(char[0])), text)
                yield from sorted(glob.glob(shell_pattern(os.path.join(glob.escape(folder), literal))))
            else:
                yield path

    # --- what a command does

    def use(self, effect, word, tool="", folders=None, under=False, follow=False, leave=None, sure=False, remote=False, source=""):
        """Weighs one effect on the files a word names."""
        shown = unmarked(word) if word != "{}" else "the files it is given"
        texts = list(dict.fromkeys(self.expand(word, sure)))
        # Known for all it names, and weighed here: the names in the line need not judge it again.
        if effect in ("write", "into", "delete") and not any(UNKNOWN in text for text in (*texts, *(folders or self.folders))):
            self.changed.append(unmarked(word))
        for text in texts:
            if UNKNOWN in text:
                self.followed = self.followed and effect not in READS
                known = os.path.basename(text.rstrip("/")) in REBUILT and effect in CHANGES
                self.weigh(effect, secret_name(unmarked(text)), shown, "")
                if (LARGE in text or under) and not known and not remote:
                    self.weigh(effect, None, shown, tool or "the command")
                continue
            elsewhere = re.match(r"[^/]+:", text)
            if remote or elsewhere:
                # Another machine's file (host:path), or one of a commit (HEAD:path): its name is all there is to judge.
                self.weigh(effect, secret_name(unmarked(text[elsewhere.end() if elsewhere else 0:])), shown, "")
                continue
            for path in dict.fromkeys(self.places(text, folders or self.folders)):
                if UNKNOWN in path:
                    self.weigh(effect, None if under and os.path.basename(path) not in REBUILT else secret_name(path), shown, tool)
                    continue
                if word == "{}" and effect in CHANGES and self.spared(path):
                    continue
                # rm takes a link away, not what it leads to.
                name = secret_name(path) or effect != "delete" and secret_name(real_path(path))
                self.weigh(effect, name, shown, "")
                if effect in CHANGES:
                    opened = account_file(path) or source and account_file(os.path.join(path, base_name(source)))
                    if opened:
                        self.asked.append(f"it changes ~/{opened}, a file that opens the account or runs at its next login")
                if under:
                    self.later.append((effect, path, shown, tool, follow, leave))
            # A bare * leaves the hidden files out in bash, not in a shell set to include them.
            if under and effect == "delete" and re.search(r"(?:^|/)\*{1,2}$", text):
                for path in self.places(text.rstrip("*") or ".", folders or self.folders):
                    if UNKNOWN not in path:
                        self.later.append((effect, path, shown, tool, follow, leave))

    def weigh(self, effect, found, word, tool):
        """The verdict, in one place. found is the secret reached, None when that could not be told; tool is given when it is
        reached with its folder."""
        if found == "" or found is False:
            return
        if effect in READS:
            way_out = WAY_OUT.get(tool, "name the files it needs").format(found or "NAME")
            self.refused.append(
                f"it reads a secret file: `{word}` can name {found}. {ADVICE}" if not tool else
                f"{tool} would read the secret file {found} under {word}; {way_out}." if found else
                f"{tool} would read {word}, a folder that is unknown or has too many files to check for secret files; {way_out}.")
        elif effect in CHANGES:
            does = {"delete": "deletes", "move": "moves"}.get(effect, "changes")
            self.asked.append(f"it {does} a secret file ({found}{f', with {word}' if tool else ''})" if found else
                              f"it {does} {word}, which could not be checked for secret files")

    def spared(self, path):
        """Whether a folder may go without a look: a build fills it again, or it is temporary and not the project's."""
        path = os.path.normpath(path)
        real = os.path.join(real_folder(os.path.dirname(path)), os.path.basename(path))
        if any(real == p or p.startswith(real.rstrip("/") + "/") for p in self.projects):
            return False
        if os.path.dirname(path) == self.home and os.path.basename(path) in HOME_FOLDERS:
            return False
        inside = max((p for p in self.projects if real.startswith(p + "/")), key=len, default=None)
        if set(os.path.relpath(real, inside).split("/") if inside else [os.path.basename(real)]) & REBUILT:
            return True
        return any(real.startswith(t + "/") and (not inside or t.startswith(inside + "/")) for t in self.temporary)

    def settle(self):
        """Looks under the folders, the reads first: they are refused, and time may run out."""
        seen = set()
        for effect, path, word, tool, follow, leave in sorted(self.later, key=lambda item: item[0] in CHANGES):
            path = os.path.normpath(path)
            linked = os.path.islink(path) and effect in CHANGES
            if (effect, path) in seen or linked or not leave and any((effect, str(p)) in seen for p in Path(path).parents):
                continue
            if effect in CHANGES and self.spared(path):
                continue
            seen.add((effect, path) if not leave else ())
            name = os.path.basename(path)
            if name in HOME_FOLDERS and os.path.dirname(path) == self.home and not leave:
                found = f"in ~/{name}"
            else:
                found = secret_under(path, follow, keep=leave and (lambda under: leave(under, word)), until=self.until,
                                     skipped=INSTALLED | REBUILT if effect in CHANGES else INSTALLED)
            self.weigh(effect, found, word, tool or "the command")

    # --- one command after the other

    def nested(self, script, values=None, remote=False):
        """What a script of its own lists; its folders and variables end with it."""
        kept = self.folders, self.values, self.unsure, self.held, self.exact
        self.values, self.exact = {**self.values, **(values or {})}, Values(self.exact.texts)
        listed = self.run(unmarked(script), remote)
        self.evaluated = self.exact.assigned
        self.folders, self.values, self.unsure, self.held, self.exact = kept
        return listed

    def run(self, command, remote=False):
        """Follows a command line; returns what its last command lists."""
        marked = with_text_marked(command)
        self.quoted, parts = marked == command and bool(re.search("['\"]", command)), fed_commands(marked)
        listings, states, saved, listing = [], [], [], None
        # Each command as its program gets it; the variables and the count of uses before each. A line that names no variable
        # needs the second no more than what it assigns.
        prints, places = [], []
        if self.names is None:
            self.names = bool(NAMED.search(unmarked(marked)))
        # What < <(...) feeds: each script inside, run where a command reads it.
        scripts = re.findall(r"<\(([^()]*)\)", command)
        # Where the substitutions of a command start, but for those that are all a $( ) outside quotes: by then the shell has
        # passed the separator before that command.
        starts = {part.inner[0].start: part for part in parts if not all(one.plain for one in part.inner)}
        for index, part in enumerate(parts):
            for char in part.before:
                if char == "(":
                    saved.append((self.folders, self.values))
                elif char == ")" and saved:
                    self.folders, self.values = saved.pop()
            if self.unsure and {part.before, starts.get(index, part).before} - {"", "&&", "|", "|&"}:
                self.folders, self.unsure = list(dict.fromkeys(self.folders + self.unsure)), []
            states.append((self.folders, self.values))
            first = part.inner[0].start if part.inner else index
            if part.inner:
                self.folders, self.values = states[first]
            if self.names:
                places.append((self.exact.texts, len(self.exact.uses)))
                self.exact.texts = places[first][0]
                own, again = self.exact.enter(part, parts[first - 1] if first else None, places[first][1])
                for use in again:
                    self.hand(use.part, use.given, use.texts, True)
            following = parts[index + 1] if index + 1 < len(parts) else None
            after = following.before or starts.get(index + 1, following).before.replace("&&", "") if following else ""
            if after == "||" and following.words[:1] in (["exit"], ["return"]):
                after = "exit"
            if part.piped and part.inner:
                # What the command before the pipe lists, not what a substitution of this one does.
                listing = listings[first - 1]
            elif part.words and not part.piped:
                reading = scripts and (part.reads or {*map(base_name, program(part.words)[:1])} & FED_NAMES)
                listing = [text for script in scripts for text in self.nested(f"({script})") or []] if reading else None
            self.held = [(self.told(one, parts[one.end - 1], listings[one.end - 1]), one.text, one.quoted,
                          one.quoted and self.says_blanks(parts[one.end - 1].words)) for one in part.inner]
            given = {chr(ord(FIRST_MARK) + place): texts for place, one in enumerate(part.inner)
                     if (texts := said(prints[one.end - 1]) if one.source[0] in "$`" else [PIPE])} if part.inner else {}
            outside, got = self.exact.texts, [part.words]
            if given or self.ahead and part.piped or self.names and NAMED.search(unmarked("\n".join((*part.typed, *part.targets)))):
                self.exact.use(part, given)
                self.exact.texts, got = self.hand(part, given, outside)
            else:
                self.ahead = []
            prints.append(got)
            self.evaluated = []
            before, listing = listing, self.perform(part, listing, after, remote)
            if any(map(GLUED.search, part.words)) or any(one.source.startswith("${") and not one.quoted for one in part.inner):
                # What a substitution gives may be several words: the text behind it then belongs to the last one.
                folders, values = self.folders, self.values
                more = self.perform(part._replace(words=[piece for word in part.words for piece in self.apart(word, part.inner)]), before, after, remote)
                listing = listing if more is None else [*(listing or []), *more]
                self.folders, self.values = list(dict.fromkeys(folders + self.folders)), values
            listings.append(listing)
            self.exact.texts = outside
            for name, texts, _ in self.evaluated if "eval" in part.words else ():
                self.exact.assign(name, texts)
            if self.names:
                self.exact.follow(part, own, given)
        for use in self.exact.finish():
            self.hand(use.part, use.given, use.texts, True)
        return listing

    def hand(self, part, given, texts, again=False):
        """Keeps a command as its program gets it, when a value that the line gives changes it. Returns the variables that a script
        in it starts with, and the words its program may get."""
        written = tuple(part.words), tuple(part.files)
        got = as_got(part, {**texts, **given})
        changed = [one for one in got if one != written]
        lines = [as_line(*one) for one in changed]
        commands = [list(words) for words, _ in got] or [part.words]
        if part.piped and self.ahead and base_name((program(part.words) or [""])[0]) in SHELLS:
            # A shell runs what the command before it prints.
            lines += [f"{ahead} | {line}" for ahead in self.ahead for line in lines or [as_line(*written)]]
        self.ahead = lines
        if lines:
            self.handed.append("\n".join(lines))
        scripts = [words for words in commands if program(words)[:1] == ["<script>"]]
        inside = {**texts, **for_script(scripts)} if scripts else texts
        for script in dict.fromkeys(unmarked(program(words)[1]) for words in scripts):
            # The others hold nothing more to expand, or perform() follows them as they stand.
            if re.search(r"[$`]", script) and (again or changed or self.spliced([script]) != [script]):
                kept, self.exact = self.exact, Values(inside)
                self.nested(script, remote=True)
                self.exact = kept
        return inside, commands

    @staticmethod
    def told(one, last, listing):
        """What a substitution lists. The names that find prints are one word between quotes, and a ${ ;} runs in this shell. A
        <( ) is the name of a pipe."""
        if one.source[0] in "<>":
            return [PIPE]
        sure = not one.source.startswith("${") and not (one.quoted and program(last.words)[:1] == ["find"])
        return listing if listing is None or sure else [*listing, UNKNOWN]

    def holds_blanks(self, word):
        """Whether a text with blanks stands between quotes in a word: what the word gives when it is split is not known."""
        return any(self.held[place_of(mark)][3] for mark in MARK.finditer(word) if place_of(mark) < len(self.held))

    @staticmethod
    def says_blanks(words):
        """Whether a command prints a text with blanks. Its words are listed one by one, and between quotes it is one value."""
        return program(words)[:1] in (["echo"], ["print"], ["printf"]) and bool(re.search(r"\s", "".join(words)))

    def apart(self, word, inner):
        """A word, cut after each substitution outside quotes; then the words in the text of a ${ ;}, which may be options."""
        cuts = [found.end() for found in GLUED.finditer(word) if not self.held[place_of(MARK.match(found[0]))][2]]
        texts = [one.text for one in (inner[place_of(mark)] for mark in MARK.finditer(word)) if one.source.startswith("${") and not one.quoted]
        return [*(word[start:end] for start, end in itertools.pairwise([0, *cuts, len(word)])), *re.findall(r"[^\s;|&'\"]+", " ".join(texts))]

    def perform(self, part, listing, after, remote):
        """Weighs what one command does, and returns the names it lists, None when it lists none."""
        for operator, target in part.files:
            if ">" in operator and not re.fullmatch(r"\d+|-", target):
                self.use("into", target, remote=remote)
            elif "<" in operator and "<<" not in operator:
                self.use("read", target, remote=remote)
        words, self.captured = self.spliced(part.words), part.nested
        if not self.quoted:
            words = [variant for word in words for variant in (brace_variants(word) if word.startswith("-") else [word])]
        if words and all(ASSIGNED.fullmatch(word) for word in words):
            for word in words:
                value = self.expand(ASSIGNED.fullmatch(word)[2], not GLUED.search(word))
                self.assign(ASSIGNED.fullmatch(word)[1], value + [UNKNOWN] * self.holds_blanks(word))
            return None
        given, words = words, program(words)
        if not words:
            return listing
        wrapped = given[:-len(words)] if words[0] != "<script>" else given[:-1]
        runner = next((base_name(w) for w in given if base_name(w) in REMOTE | SHELLS), "")
        remote = remote or runner in REMOTE and runner in map(base_name, wrapped)
        fed = {"xargs", "parallel"} & set(map(base_name, wrapped))
        if fed:
            for option, path in itertools.pairwise(wrapped):
                if option in ("-a", "--arg-file"):
                    self.use("read", path, remote=remote)
            words = self.placed(wrapped, words)
            kept, self.values = self.values, {**self.values, "{}": [UNKNOWN] if listing is None else listing}
        try:
            return self.act(given, words, listing, after, remote, part.piped)
        finally:
            if fed:
                self.values = kept

    def spliced(self, words):
        """The words, a variable that holds several replaced by them: O='-rf .'; rm $O."""
        found = []
        for word in words:
            values = self.values.get(word[1:].strip("{}")) if re.fullmatch(r"\$\w+|\$\{\w+\}", word) else None
            if values and len(values) == 1 and (not found or re.search(r"\s", values[0])) and UNKNOWN not in values[0]:
                found += values[0].split()
            else:
                found.append(word)
        return found

    @staticmethod
    def placed(wrapped, words):
        """An xargs command with {} where the names it is fed go: in place of -I's word, else at the end."""
        for i, word in enumerate(wrapped):
            marker = re.fullmatch(r"(?:-[IJ]|--replace=)(.*)|-i|--replace", word)
            if marker:
                marker = marker[1] or (wrapped[i + 1] if word in ("-I", "-J") and i + 1 < len(wrapped) else "{}")
                return [w.replace(marker, "{}") for w in words]
        return words if "parallel" in map(base_name, wrapped) and "{}" in words else words + ["{}"]

    def act(self, given, words, listing, after, remote, piped):
        name, args = base_name(words[0]), words[1:]
        if name == "trap" and args:
            self.traps.append((args[0], remote))
            return None
        if name in ("<script>", "eval") or not args and re.search(r"\s", words[0]):
            # A shell's own arguments are $0, $1 ... in its script.
            rest = given[given.index(args[0]) + 1:] if name == "<script>" and args[0] in given else []
            rest += ["{}"] if name == "<script>" and "{}" in args[1:] + words[2:] and "{}" not in rest else []
            values = {str(i): self.expand(word) for i, word in enumerate(rest)}
            values["@"] = values["*"] = [text for i, texts in values.items() if i != "0" for text in texts]
            script = args[0] if name == "<script>" else " ".join(args) or words[0]
            # The text of a quoted substitution is part of the script.
            script = MARK.sub(lambda mark: self.held[place_of(mark)][1] if self.held[place_of(mark)][2] else mark[0], script)
            return self.nested(script, values if rest else None, remote)
        if name == "for" and args[1:2] == ["in"]:
            self.assign(args[0], [text for word in args[2:] for text in self.expand(word, not GLUED.search(word))])
            return None
        if name in ("export", "local", "declare", "typeset", "readonly"):
            for found in filter(None, map(ASSIGNED.fullmatch, args)):
                self.assign(found[1], self.expand(found[2], True))
            return None
        if name in ("read", "mapfile", "readarray"):
            for word in args:
                self.assign(word, listing or [UNKNOWN])
            return None
        if name in ("cd", "pushd"):
            self.move([w for w in args if not w.startswith("-") or w == "-"], after, piped)
            return None
        # After a mkdir a cd succeeds, and after set -e nothing follows one that fails.
        self.made = self.made or name == "mkdir" or name == "set" and any(re.match(r"-\w*e", word) for word in args)
        if name == "find":
            return self.find(args, after, remote)
        if name in ("fd", "fdfind") and not remote:
            return self.fd(words, after)
        row, uses, options = described(words)
        self.followed = self.followed and row is not None and not {"code", "run"} & {effect for effect, _, _ in uses}
        if row is None:
            return [UNKNOWN]
        folders = self.folders
        moves = [word for effect, word, _ in uses if effect == "folder"]
        if name == "git":
            ahead = args[:len(args) - len(subcommand(words))]
            moves += [ahead[i + 1] for i, word in enumerate(ahead[:-1]) if word == "-C"]
        for word in moves:
            folders = [os.path.join(f, text) for f in folders for text in self.expand(word, True)]
        if not remote and any(UNKNOWN in folder for folder in folders):
            folders = [UNKNOWN]
        if name == "git" and not remote and self.git(subcommand(words)[0], uses, options, folders):
            return self.lists(name, words, uses, options, listing, folders)
        if name == "rg" and not remote:
            configured = any(word.startswith("RIPGREP_CONFIG_PATH=") for word in given) or os.environ.get("RIPGREP_CONFIG_PATH")
            reached = self.rg(uses, options, folders, configured)
            if "--files" in options:
                return reached
        if listing and not {"xargs", "parallel"} & set(map(base_name, given)) and any(
                effect == "fed" and (word in ("", "-") or self.expand(word, True) == [PIPE]) for effect, word, _ in uses):
            kept, self.values = self.values, {**self.values, "{}": listing}
            self.use("read", "{}", name)
            self.values = kept
        under = "always" in row.under or bool(row.under & options)
        weighed = False
        source = next((word for effect, word, option in uses if effect in ("read", "move") and not option), "")
        follow, leave = any(effect == "follow" for effect, _, _ in uses), self.leaves(name, uses)
        for effect, word, option in uses:
            if effect == "@read":
                word = unmarked(word)
                effect, word = "read", re.split(r"(?:^|=)[@<]|(?<=[\w])@", word, maxsplit=1)[-1].split(";")[0] if "@" in word or "=<" in word else ""
            if effect not in READS | CHANGES or not word or word == "-":
                continue
            deep = under and effect not in ("into", "run") and (not option or name == "hdiutil")
            weighed = weighed or deep
            self.use(effect, word, base_name(words[0]) if deep else "", folders, deep, follow, leave, True, remote,
                     source if effect == "into" else "")
        if under and "." in row.under and not weighed and not remote:
            self.use("read", ".", name, folders, True, False, leave)
        return self.lists(name, words, uses, options, listing, folders)

    def move(self, targets, after, piped):
        """A cd: into the folder when it surely succeeds, else into either; a cd in a pipe moves nothing after it."""
        if piped or after in ("|", "|&"):
            return
        if targets == ["-"]:
            self.folders = [UNKNOWN]
            return
        moved = []
        for folder, text in itertools.product(self.folders, self.expand(targets[0], True) if targets else [self.home]):
            moved += [os.path.normpath(p) if UNKNOWN not in p else UNKNOWN for p in self.places(text, [folder])]
        sure = self.made or after == "exit" or moved and all(os.path.isdir(p) or UNKNOWN in p for p in moved)
        kept, self.folders = self.folders, list(dict.fromkeys(moved)) or self.folders
        if len(self.folders) > MAX_VALUES:
            raise Limit("the command moves through too many folders")
        if after == "||" or not sure and after != "&&":
            self.folders = list(dict.fromkeys(self.folders + kept))
        elif not sure:
            self.unsure = kept

    def leaves(self, name, uses):
        """Which paths count, by the options that leave some out: a test on a path under an operand, or None."""
        rules = {kind: [unmarked(w).rstrip("/") for e, w, _ in uses if e == kind] for kind in (
            "skip", "skipname", "skipdir", "again", "only")}
        for effect, word, _ in uses:
            if effect == "skipfrom":
                try:
                    lines = Path(self.folders[0], unmarked(word)).read_text(encoding="utf-8").splitlines()
                except (OSError, ValueError):
                    lines = ["!"]
                # A line that takes a path back in (! or +) needs the program's own order: nothing is left out by such a file.
                rules["skip"] += [] if any(line[:1] in "!+" for line in lines if line) else [
                    line.strip().rstrip("/") for line in lines if line.strip() and line[0] != "#"]
        if not any(rules.values()):
            return None

        def matches(patterns, path, operand):
            if name == "zip":
                # zip compares the whole path as it stores it, the operand included.
                above = os.path.normpath(operand).strip("/")
                return any(fnmatch.fnmatchcase(path if above in (".", "") else f"{above}/{path}", p) for p in patterns)
            parts = path.split("/")
            for pattern in patterns:
                anchored = pattern.startswith(("/", "./"))
                globs = pattern.removeprefix(".").strip("/").split("/") if anchored else pattern.split("/")
                for start in range(1 if anchored else len(parts)):
                    ahead = parts[start:start + len(globs)]
                    if len(ahead) == len(globs) and all(map(fnmatch.fnmatchcase, ahead, globs)):
                        return True
            return False

        def counts(path, operand):
            *above, last = path.split("/")
            if any(fnmatch.fnmatchcase(part, pattern) for part in above for pattern in rules["skipdir"]):
                return False
            if rules["only"]:
                return matches(rules["only"], path if name == "zip" else last, operand)
            left_out = matches(rules["skip"], path, operand) or any(fnmatch.fnmatchcase(last, p) for p in rules["skipname"])
            return not left_out or matches(rules["again"], path, operand)
        return counts

    # --- the programs whose reach is more than their operands

    def rg(self, uses, options, folders, configured):
        """ripgrep leaves ignored and hidden files out, until an option, a glob or a folder outside git says otherwise. With
        --files it reads none, and lists them."""
        listed = []
        everything = bool(configured or "RIPGREP_CONFIG_PATH" in self.values
                          or any(o in ("-u", "--unrestricted") or o.startswith("--no-ignore") for o in options))
        hidden = everything and "-u" not in options or bool({"--hidden", "-.", "-uu", "-uuu"} & options)
        globs = [unmarked(word) for effect, word, _ in uses if effect == "glob"]
        follow = any(effect == "follow" for effect, _, _ in uses)
        operands = [word for effect, word, option in uses if not option and (effect == "read" or "--files" in options)] or ["."]
        for word in operands:
            for text in self.expand(word, True):
                if UNKNOWN in text:
                    if everything:
                        listed.append(LARGE)
                    continue
                for path in self.places(text, folders):
                    if UNKNOWN in path or not os.path.isdir(path):
                        continue
                    found = glob_secret(path, globs, hidden, follow, self.until, everything)
                    listed += [LARGE] if found is None else [os.path.join(path, found)] if found else []
                    if "--files" not in options:
                        self.weigh("read", found, unmarked(word), "rg")
            if LARGE in listed and "--files" not in options:
                self.weigh("read", None, unmarked(word), "rg")
        return listed

    def git(self, sub, uses, options, folders):
        """The git commands that reach the files git does not track. True when that is all there is to weigh."""
        named = [unmarked(word) for _, word, option in uses if not option]
        tracked = ["--exclude-standard"]
        if options & {"-n", "--dry-run"}:
            return sub in ("clean", "add")
        if sub == "clean":
            leave = [f"--exclude={unmarked(word)}" for effect, word, _ in uses if effect == "skip"]
            listed = ["--ignored", *tracked] if "-X" in options else leave if "-x" in options else tracked + leave
            self.untracked("delete", folders, [*listed, "--", *named], "git clean")
        elif sub == "stash" and named[:1] in ([], ["push"], ["save"]):
            if options & {"-a", "--all", "-u", "--include-untracked"}:
                paths = named[1:] if named[:1] == ["push"] else []
                self.untracked("delete", folders, [*([] if options & {"-a", "--all"} else tracked), "--", *paths], "git stash")
        elif sub == "add" and not options & {"-u", "--update"} and (named or options & {"-A", "--all"}):
            self.untracked("read", folders, [*([] if options & {"-f", "--force"} else tracked), "--", *named], "git add")
        return sub == "clean"

    def untracked(self, effect, folders, options, tool):
        for folder in folders:
            files = git_files(folder, "--others", *options) if UNKNOWN not in folder else None
            if files is None:
                self.weigh(effect, None, "the project", tool)
                continue
            for path in files:
                # git lists a repository inside this one as a folder; it stays, unless clean is forced twice.
                if not set(path.split("/")[:-1]) & (REBUILT | INSTALLED) and secret_name(path):
                    self.weigh(effect, path, "the project", tool)
                    break

    def lists(self, name, words, uses, options, listing, folders):
        """The names a command prints for the next one: strings, UNKNOWN among them when they cannot be told."""
        operands = [word for _, word, option in uses if not option]
        if name in ("echo", "print"):
            # To these an unknown option is text.
            operands = list(itertools.dropwhile(re.compile(r"-[neE]+").fullmatch, words[1:]))
        texts = [text for word in dict.fromkeys(operands) for text in self.expand(word, True)] if name in PRINTS else []
        if name in ("echo", "print", "printf"):
            texts = [t for text in texts for t in unmarked(text).replace("\\n", " ").replace("\\0", " ").split()]
            return [UNKNOWN if "%" in text else text for text in texts] + [UNKNOWN] * any(map(self.holds_blanks, operands))
        if name == "pwd":
            return folders
        if name == "mktemp":
            return [os.path.join(self.values["TMPDIR"][0], "\1new")]
        if name in ("dirname", "realpath", "readlink"):
            return [UNKNOWN if UNKNOWN in t else os.path.dirname(t) or "." if name == "dirname" else t for t in texts]
        if name == "ls":
            found = []
            for text in texts or ["."]:
                for path in self.places(text, folders) if UNKNOWN not in text else ():
                    try:
                        names = os.listdir(path) if os.path.isdir(path) and "-d" not in options else [path]
                    except OSError:
                        names = [LARGE]
                    found += [n for n in names if not n.startswith(".") or {"-a", "-A", "--all", "--almost-all"} & options]
            return found
        if name == "git":
            return self.git_lists(subcommand(words), folders)
        if name == "rg":
            # It leaves ignored files out, or has been refused.
            return []
        if any(effect in READS for effect, _, option in uses if not option) or listing is None:
            return [] if name in ("grep", "egrep", "fgrep") else [UNKNOWN]
        if name in ("grep", "egrep", "fgrep"):
            return self.filtered(uses, options, listing)
        return listing if name in ("sort", "uniq", "head", "tail", "tac", "cat", "tee", "shuf") else [*listing, UNKNOWN]

    @staticmethod
    def git_lists(rest, folders):
        if rest[:2] == ["rev-parse", "--show-toplevel"]:
            return [str(toplevel(folder) or folder) for folder in folders]
        if rest[:1] == ["ls-files"] and {"-o", "--others"} & set(rest):
            kept = [word for word in ("--exclude-standard", "-i", "--ignored") if word in rest]
            found = [git_files(folder, "--others", *kept) for folder in folders]
            return [LARGE] if None in found else [path for paths in found for path in paths]
        if any(word.startswith("--ignored") for word in rest):
            return [LARGE]
        # The other commands list what git tracks.
        return [] if rest[:1] and rest[0] in ("ls-files", "diff", "status", "grep", "show", "ls-tree", "log") else [UNKNOWN]

    @staticmethod
    def filtered(uses, options, listing):
        """The names a grep in a pipe lets through, for a pattern simple enough to be sure of."""
        patterns = [unmarked(word) for effect, word, _ in uses if effect == "text"]
        simple = len(patterns) == 1 and re.fullmatch(r"(?:[\w/^$|\\ -]|\.\*?)*", patterns[0]) and patterns[0].count(".*") < 3
        if not simple or options - {"-v", "-i", "-E", "-e", "-vE", "-iE", "-vi", "-iv", "-Ev", "--invert-match"} - {f"-e={p}" for p in patterns}:
            return listing
        try:
            pattern = re.compile(patterns[0] if "-E" in options else re.sub(r"\\?\|", lambda m: "|" if m[0] == r"\|" else r"\|", patterns[0]),
                                 re.I if "-i" in options else 0)
        except re.error:
            return listing
        out = {"-v", "--invert-match"} & options
        return [text for text in listing if UNKNOWN in text or bool(pattern.search(text)) != bool(out)]

    # --- find

    def find(self, args, after, remote):
        """find's own tests decide what it deletes, hands to a command, or prints."""
        cut = next((i for i, word in enumerate(args) if word.startswith("-") and word not in ("-H", "-L", "-P") or word in ("(", "!")), len(args))
        starts = [word for word in args[:cut] if word not in ("-H", "-L", "-P")] or ["."]
        test, actions, limits = found_by(args[cut:])
        if remote:
            return [UNKNOWN]
        wanted = {i for i, (kind, _) in enumerate(actions) if kind != "print"} | ({
            i for i, (kind, _) in enumerate(actions) if kind == "print"} if self.captured or after in ("|", "|&", ")") else set())
        if not wanted:
            return None
        reached = {i: [] for i in range(len(actions))}
        # -delete looks at a folder after what it holds, so nothing is pruned before it.
        pruned = set() if any(kind == "delete" for kind, _ in actions) else reached.setdefault("pruned", set())
        for start in [text for word in starts for text in self.expand(word)]:
            entries = None if UNKNOWN in start else walked(
                [(start, p) for p in self.places(start, self.folders)], limits, self.until, pruned, lambda *entry: test(entry, reached))
            if entries is None:
                # Too many to look at: only what the tests say of any secret's name is left to judge.
                for name in EXAMPLES:
                    test((LARGE, name, None, False), reached)
                test((UNKNOWN, None, None, True), reached)
        for i, (kind, inner) in enumerate(actions):
            if kind == "delete":
                self.given(reached[i], ["rm"], False)
            elif kind == "exec" and inner:
                self.given(reached[i], inner, True)
        return [path for i, (kind, _) in enumerate(actions) if kind == "print" for path in reached[i]]

    def fd(self, words, after):
        """fd as the find it stands for. It leaves ignored and hidden files out, until an option says otherwise."""
        cut = next((i for i, word in enumerate(words) if word in ("-x", "-X", "--exec", "--exec-batch")), len(words))
        _, uses, options = described(words[:cut])
        if not {"-H", "--hidden", "-I", "--no-ignore", "--no-ignore-vcs", "-u", "--unrestricted"} & options:
            return []
        endings = [["-o", "-name", f"*.{word}"] for _, word, option in uses if option in ("-e", "--extension")]
        tests = ["(", *sum(endings, [])[1:], ")"] if endings else []
        for effect, word, option in uses:
            if option in ("-E", "--exclude"):
                tests += ["!", "-name", word]
            elif option in ("-t", "--type"):
                tests += ["-type", word[0]]
            elif effect == "text" and word != ".":
                tests += ["-iname", f"*{word}*"] if re.fullmatch(r"[\w-]+", word) else ["-regex", word]
        inner = words[cut + 1:]
        action = ["-exec", *inner, *([] if "{}" in inner else ["{}"]), ";"] if inner else ["-print"]
        return self.find([word for effect, word, _ in uses if effect == "name"] + tests + action, after, False)

    def given(self, paths, words, placed):
        """Runs a command on the paths find hands it, in place of {}."""
        if not paths:
            return
        kept, self.values = self.values, {**self.values, "{}": paths}
        words = words if placed else [*words, "{}"]
        self.act(words, program(words) or ["true"], None, "", False, False)
        self.values = kept


PRINTS = {"echo", "print", "printf", "dirname", "realpath", "readlink", "ls"}


def git_files(folder, *options):
    """The paths a git ls-files run prints from a folder, none outside a repository, None when git cannot answer."""
    if not toplevel(os.path.realpath(folder)):
        return []
    try:
        done = subprocess.run(["git", "-C", folder, "-c", "core.fsmonitor=false", "ls-files", "-z", *options], capture_output=True, timeout=1)
    except (OSError, subprocess.SubprocessError):
        return None
    return [os.fsdecode(path) for path in done.stdout.split(b"\0") if path] if done.returncode == 0 else None


# find's tests that take a value the guard does not look at: they may hold or not.
MAYBE = {"-size", "-mtime", "-mmin", "-newer", "-user", "-group", "-perm", "-regex", "-iregex", "-atime", "-ctime", "-cmin", "-amin",
         "-links", "-inum", "-samefile", "-lname", "-xtype", "-fstype", "-regextype", "-uid", "-gid", "-used", "-newermt"}


def found_by(words):
    """A find expression as (its test, its actions, its depth limits). A test says 1, 0 or, when it cannot tell, 0.5; each
    action reached notes the path."""
    words, actions, limits = [unmarked(word) for word in words], [], {"-mindepth": 0, "-maxdepth": 1 << 30}

    def action(kind, inner=()):
        actions.append((kind, list(inner)))
        index = len(actions) - 1

        def note(entry, reached):
            reached[index].append(entry[0])
            return 1
        return note

    def matching(value, pattern, fold):
        return 0.5 if value is None else float(fnmatch.fnmatchcase(value.lower(), pattern.lower()) if fold else fnmatch.fnmatchcase(value, pattern))

    def primary():
        word = words.pop(0) if words else ")"
        if word == "(":
            inside = either()
            if words[:1] == [")"]:
                words.pop(0)
            return inside
        if word in ("!", "-not"):
            inside = primary()
            return lambda entry, reached: 1 - inside(entry, reached)
        if word in ("-exec", "-execdir", "-ok", "-okdir"):
            end = next((i for i, w in enumerate(words) if w == ";" or w == "+" and words[i - 1:i] == ["{}"]), len(words))
            inner = words[:end]
            del words[:end + 1]
            return action("exec", inner)
        if word == "-delete":
            return action("delete")
        if word in ("-print", "-print0", "-ls") or word in ("-printf", "-fprint", "-fls") and words:
            del words[:word in ("-printf", "-fprint", "-fls")]
            return action("print")
        if word in limits and words:
            limits[word] = int(words.pop(0)) if words[0].isdigit() else limits.pop(word)
            return lambda entry, reached: 1
        if word in ("-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename", "-type") and words:
            value = words.pop(0)
            if word == "-type":
                return lambda entry, reached: float("d" in value if entry[3] else bool(set(value) - {"d", ","}))
            if word.endswith("name") and "whole" not in word:
                return lambda entry, reached: (0.0 if entry[1] is None and value in REBUILT else
                                               matching(entry[1], shell_pattern(value), word == "-iname"))
            return lambda entry, reached: matching(None if UNKNOWN in entry[0] else entry[0], shell_pattern(value), word.startswith("-i"))
        if word == "-empty":
            return lambda entry, reached: 0.5 if entry[2] is None else float(empty(entry[2]))
        if word == "-prune":
            return lambda entry, reached: reached.setdefault("pruned", set()).add(entry[2]) or 1
        if word in MAYBE and words:
            words.pop(0)
        return lambda entry, reached: 0.5 if word in MAYBE else 1

    def both():
        tests = [primary()]
        while words and words[0] not in (")", "-o", "-or", ","):
            del words[:words[0] in ("-a", "-and")]
            tests.append(primary())

        def test(entry, reached):
            value = 1
            for one in tests:
                value = min(value, one(entry, reached))
                if not value:
                    break
            return value
        return test

    def either():
        tests = [both()]
        while words and words[0] in ("-o", "-or", ","):
            words.pop(0)
            tests.append(both())

        def test(entry, reached):
            value = 0
            for one in tests:
                value = max(value, one(entry, reached))
                if value == 1:
                    break
            return value
        return test

    test = either() if words else lambda entry, reached: 1
    if not actions:
        tested, shown = test, action("print")
        return lambda entry, reached: tested(entry, reached) and shown(entry, reached), actions, limits
    return test, actions, limits


def empty(path):
    try:
        return not os.listdir(path) if os.path.isdir(path) else not os.path.getsize(path)
    except OSError:
        return False


def walked(starts, limits, until, pruned, visit):
    """Shows find's test each path under the starts, as (its name as find prints it, its last part, its path, whether it is a
    folder); None when there are too many. Installed code is not entered, nor what the test prunes."""
    todo, seen = [(shown, path, 0) for shown, path in starts], 0
    while todo:
        shown, path, depth = todo.pop()
        folder = os.path.isdir(path) and not os.path.islink(path)
        if not os.path.lexists(path):
            continue
        if depth >= limits["-mindepth"]:
            visit(shown, os.path.basename(os.path.normpath(shown)), path, folder)
        if not folder or path in pruned or depth >= limits["-maxdepth"] or os.path.basename(path) in INSTALLED | {".git"}:
            continue
        try:
            names = os.listdir(path)
        except OSError:
            continue
        seen += len(names)
        if seen > WALK_LIMIT or time.monotonic() > until:
            return None
        todo += [(f"{shown.rstrip('/')}/{name}", os.path.join(path, name), depth + 1) for name in names]
    return seen


def verdict(command, folder, seconds=1.2):
    """(why the command is refused, why a person must agree, its commands as their programs get them), a reason "" when there is
    none, and the third for those that a value of the line changes. ValueError or RecursionError when it cannot be read."""
    line = Line(folder, time.monotonic() + seconds)
    line.run(command)
    for script, remote in line.traps:
        line.nested(script, remote=remote)
    line.settle()
    # What the table does not know is judged by the names in the line, as everything once was: a program that is not in it,
    # a name inside code, a glob wherever it expands. Text is no name, and a changed file is no read.
    tokens = [bare if bare in line.changed else t for t in re.split(TOKEN_SPLIT, without_code_accessors(without_written_text(command)))
              if t for bare in [t.replace("\\", "")]]
    # Quotes join a shell word (sub/'.e'*), so they are dropped rather than split on.
    whole = without_inert_heredocs(command)
    shell_tokens = shell_words(whole)
    # The same words with quoted glob characters made inert, only where quotes surely stay quotes.
    if quotes_inert(command):
        whole = re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: m.group(0).translate(QUOTED_GLOB), whole)
    globs = [any(char in t for char in "*?[") for t in shell_words(whole)]
    bases = directories(command, folder)

    def mentioned(left_out):
        kept, unquoted = without_words(shell_tokens, [whole for _, whole in left_out], shell_words, globs)
        typed = [whole if whole in tokens else text for text, whole in left_out]
        return mentioned_secrets(without_words(tokens, typed, re.compile(TOKEN_SPLIT).split)[0], kept, bases, unquoted)
    secrets, culprits = mentioned([])
    if secrets:
        secrets, culprits = mentioned(text_words(command) + [(word, word) for word in line.changed])
    if secrets and READERS & set(re.split(TOKEN_SPLIT, command)) and not (line.asked and line.followed):
        line.refused.append(f"it reads a secret file: {', '.join(f'`{word}`' for word in culprits)} can name {', '.join(secrets)}. {ADVICE}")
    elif secrets and not line.asked:
        line.asked.append(f"The command mentions a secret file ({', '.join(secrets)}).")
    return next(iter(line.refused), ""), "; ".join(dict.fromkeys(line.asked)), list(dict.fromkeys(line.handed))


# The programs of the table that read their operands: one of them beside a secret's name is taken for a read of it. A dot is
# the current folder far more often than it is source.
READERS = {name for name, lines in LINES.items() for line in lines
           if not row_of(line).needs and {"read", "read*"} & set(row_of(line).operands)} - {"."}
