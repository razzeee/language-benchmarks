import hashlib
import itertools
import json
import urllib.request

REV = "0e90979cd3e180ba52350dc0aea21c9154237f90"
UPSTREAM = f"https://raw.githubusercontent.com/anomalyco/blood-benchmarks/{REV}/benches/clbg-kernels/fannkuch-redux/"
FILES = {
    "main.blood": "27ad1514e881c622383b38946f0b4665bca073dad9a4f11cd13132f3e9e76cfb",
    "package.blood": "2f3e72c6f4be4dc525a22aebde3b0c03d49bd0704ff518bc8e969091545ce342",
    "c/main.c": "ab931ad23db0db1337a3c3897e3fba5c6d3758be6f9b5d2c864d458a9193b4d8",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def upstream(cache):
    sources = {}
    for name, expected in FILES.items():
        file = cache / REV / name
        if not file.exists():
            with urllib.request.urlopen(UPSTREAM + name, timeout=30) as response:
                data = response.read()
            if digest(data) != expected:
                raise ValueError(name)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        data = file.read_bytes()
        if digest(data) != expected:
            raise ValueError(f"source hash mismatch: {file}")
        sources[name] = data.decode()
    return sources


def corpus():
    inputs, expected = bytearray(), bytearray()
    for active, epoch, ticket in itertools.product(range(2), range(256), range(256)):
        inputs.extend(f"0 {active} {epoch} {ticket}\n".encode())
        expected.extend(b"1\n" if active and epoch == ticket else b"0\n")
    return bytes(inputs), bytes(expected)


CONTRACT = {
    "schema_version": 1,
    "semantics": "proof-pure-unsigned-v2",
    "functions": {
        "publish": {
            "parameters": [["active", "bool"], ["epoch", "u8"], ["ticket", "u8"]],
            "returns": "bool",
            "requires": [],
            "ensures": ["(result == (active && (epoch == ticket)))"],
        }
    },
}

HOST_C = """#include <stdio.h>
#include <stdbool.h>
int main(void) {
    unsigned id,a,e,t;
    while (scanf("%u%u%u%u",&id,&a,&e,&t)==4)
        printf("%d\\n", (int)publish(a,e,t));
    return 0;
}
"""
HOST_RS = """
fn main() {
    let input = std::io::read_to_string(std::io::stdin()).unwrap();
    let mut output = String::new();
    for line in input.lines() {
        let mut cols = line.split_whitespace().skip(1).map(|s| s.parse::<u8>().unwrap());
        let b = publish(cols.next().unwrap()!=0,cols.next().unwrap(),cols.next().unwrap());
        output.push_str(if b {"1\\n"} else {"0\\n"});
    }
    print!("{}",output);
}
"""
HOST_JS = """import fs from 'node:fs';
const lines=fs.readFileSync(0,'utf8').trimEnd().split('\\n');
const answers=lines.map(line=>{
  const [,a,e,t]=line.split(' ').map(Number);
  return Number(CALL);
});
console.log(answers.join('\\n'));
"""


def policy(lang, edit=False):
    expr = "active && (ticket == epoch)" if edit else "active && (epoch == ticket)"
    if lang.startswith("gilt"):
        src = (
            "fn publish(active:bool,epoch:u8,ticket:u8) -> bool\n"
            "ensures result == (active && (epoch == ticket));\n{ " + expr + " }\n"
        )
        files = {"policy.gilt": src, "trusted.json": json.dumps(CONTRACT)}
        if lang == "gilt-wasm":
            files["host.mjs"] = policy("blood-wasm", edit)["host.mjs"].replace(
                "policy.wasm", "out/program.wasm"
            )
        if lang == "gilt-js":
            files["host.mjs"] = (
                "import {publish} from './out/program.mjs';\n"
                + HOST_JS.replace("CALL", "publish(!!a,BigInt(e),BigInt(t))")
            )
        return files
    if lang in ("rust", "verus"):
        sig = "fn publish(active:bool,epoch:u8,ticket:u8)"
        if lang == "rust":
            src = sig + " -> bool { " + expr + " }\n"
        else:
            src = (
                "use vstd::prelude::*;\nverus! {\n" + sig + " -> (r:bool)\n"
                "ensures r == (active && (epoch == ticket))\n{ " + expr + " }\n}\n"
            )
        return {"main.rs": src + HOST_RS}
    if lang in ("c", "cpp"):
        src = (
            "#include <stdbool.h>\nbool publish(bool active,unsigned char epoch,unsigned char ticket){return "
            + expr
            + ";}\n"
        )
        return {"main.c" if lang == "c" else "main.cpp": src + HOST_C}
    if lang in ("blood", "blood-wasm"):
        files = {
            "package.blood": 'Package { name: "policy", version: "0.1.0", ffi: Ffi { symbols: ["publish"] } }\n',
            "main.blood": (
                'namespace policy\n@export("publish")\n'
                "pub fn publish(active:u8,epoch:u8,ticket:u8) -> u8 {\n"
                "    if "
                + expr.replace("active", "active != 0")
                + " { 1 } else { 0 }\n}\n"
            ),
        }
        if lang == "blood":
            files["host.c"] = (
                "extern unsigned char publish(unsigned char,unsigned char,unsigned char);\n"
                + HOST_C
            )
        else:
            files["host.mjs"] = (
                "import {readFileSync} from 'node:fs';\n"
                "const {instance}=await WebAssembly.instantiate(readFileSync('policy.wasm'));\n"
                + HOST_JS.replace("CALL", "instance.exports.publish(a,e,t)")
            )
        return files
    if lang == "typescript":
        src = (
            "export function publish(active:boolean,epoch:number,ticket:number):boolean{return "
            + expr.replace("==", "===")
            + ";}\n"
        )
        return {
            "policy.mts": src,
            "host.mjs": "import {publish} from './policy.mjs';\n"
            + HOST_JS.replace("CALL", "publish(!!a,e,t)"),
        }
    if lang == "go":
        return {
            "main.go": """package main
import ("bufio"; "fmt"; "os")
func publish(active bool, epoch, ticket uint8) bool { return """
            + expr
            + """ }
func main(){
 r,w:=bufio.NewReader(os.Stdin),bufio.NewWriter(os.Stdout); defer w.Flush()
 var id,a,e,t uint8
 for {if _,err:=fmt.Fscan(r,&id,&a,&e,&t);err!=nil {break}
 if publish(a!=0,e,t) {fmt.Fprintln(w,1)} else {fmt.Fprintln(w,0)}}
}
"""
        }
    if lang == "elm":
        config = {
            "type": "application",
            "source-directories": ["."],
            "elm-version": "0.19.1",
            "dependencies": {
                "direct": {"elm/core": "1.0.5", "elm/json": "1.1.3"},
                "indirect": {},
            },
            "test-dependencies": {"direct": {}, "indirect": {}},
        }
        return {
            "elm.json": json.dumps(config),
            "Main.elm": """port module Main exposing (main)
import Platform
port report : List Bool -> Cmd msg
publish : Bool -> Int -> Int -> Bool
publish active epoch ticket = """
            + expr
            + """
main : Program (List (Bool,Int,Int)) () Never
main = Platform.worker { init = \\xs -> ((), report (List.map (\\(a,e,t) -> publish a e t) xs)), update = \\msg _ -> never msg, subscriptions = \\_ -> Sub.none }
""",
            "host.cjs": """const flags=require('fs').readFileSync(0,'utf8').trimEnd().split('\\n').map(l=>{
const [,a,e,t]=l.split(' ').map(Number);return [!!a,e,t]});
require('./app.js').Elm.Main.init({flags}).ports.report.subscribe(xs=>console.log(xs.map(Number).join('\\n')));
""",
        }
    if lang == "roc":
        return {
            "Policy.roc": "Policy := [Policy]\npublish : Bool, U8, U8 -> Bool\npublish = |active,epoch,ticket| "
            + expr.replace("&&", "and")
            + "\n"
        }
    if lang == "mojo":
        return {
            "policy.mojo": "def publish(active: Bool, epoch: UInt8, ticket: UInt8) -> Bool:\n    return "
            + expr.replace("&&", "and")
            + "\n"
        }
    if lang == "bend":
        args = "ticket, epoch" if edit else "epoch, ticket"
        return {
            "Policy.bend": "import Base\n\ndef publish(+active: Bool, +epoch: U32, +ticket: U32) -> Bool:\n  Bool.and(active, U32.is_eq("
            + args
            + "))\n"
        }
    if lang == "lean":
        return {
            "Policy.lean": "def publish (active : Bool) (epoch ticket : UInt8) : Bool := "
            + expr
            + "\n"
        }
    if lang == "valen":
        return {
            "src/main.vale": """import v.builtins.arith.*;
import v.builtins.logic.*;
import v.builtins.implicit_clone.*;
import v.builtins.drop.*;
extern func col() int;
extern func emit(n int);
func publish(active bool, epoch int, ticket int) bool {return """
            + expr.replace("&&", "and")
            + """;}
exported func main() int {
  while (col() == 0) {
    a = col();
    e = col();
    t = col();
    emit(if (publish(a == 1, e, t)) {1} else {0});
  }
  return 0;
}
""",
            "src/native/host.c": """#include <stdio.h>
int main_col(void){int n;return scanf("%d",&n)==1?n:-1;}
void main_emit(int n){printf("%d\\n",n);}
""",
        }
    raise ValueError(lang)
