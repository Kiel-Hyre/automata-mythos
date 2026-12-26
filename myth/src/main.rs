//! The myth command as a program of its own: myth hello.myth --run
//!
//! It does the same as bin/myth.mjs. WebAssembly needs something to run in, so
//! only --run needs Node.js.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};
use std::time::{SystemTime, UNIX_EPOCH};

use mythos::compiler::{compile, format, Output, Project};
use mythos::errors::MythError;
use mythos::nodes::Name;
use mythos::runtime::Settings;
use mythos::text::count;

const HELP: &str = "Compiles and runs Mythos programs.

  myth hello.myth                  compile it, and show the steps
  myth hello.myth --run            compile and run it, and only show what it shows
  myth hello.myth --compile --run  both

  --format   tidy the spacing of the file first
  --wat      show the WebAssembly that it compiles to
  --trust    let the program use all files and settings of this computer, and not
             only the files in the folder that you are in
  --version  show which Mythos this is
  --help     show this

Running a program needs Node.js 22.13 or newer, from https://nodejs.org";

const OPTIONS: [&str; 7] = ["--compile", "--run", "--format", "--wat", "--trust", "--version", "--help"];

/// What runs a program in Node, see the folder runner
const RUNNER: [(&str, &str); 6] = [
    ("computer.mjs", include_str!("../runner/computer.mjs")),
    ("lock.mjs", include_str!("../runner/lock.mjs")),
    ("mythos.mjs", include_str!("../runner/mythos.mjs")),
    ("run.mjs", include_str!("../runner/run.mjs")),
    ("start.mjs", include_str!("../runner/start.mjs")),
    ("thread.mjs", include_str!("../runner/thread.mjs")),
];

const MAX_FILES: usize = 200; // to look for tips in

fn main() -> ExitCode {
    // The compiler calls itself for a block in a block, and that needs room
    let work = std::thread::Builder::new().stack_size(64 << 20).spawn(run).expect("a thread");
    ExitCode::from(work.join().unwrap_or(1))
}

fn say(message: impl std::fmt::Display) -> u8 {
    eprintln!("{message}");
    1
}

fn run() -> u8 {
    let (options, files): (Vec<String>, Vec<String>) = std::env::args_os().skip(1)
        .map(|given| given.to_string_lossy().into_owned()).partition(|given| given.starts_with("--"));
    let has = |name: &str| options.iter().any(|option| option == name);
    if let Some(unknown) = options.iter().find(|option| !OPTIONS.contains(&option.as_str())) {
        say(format_args!("Unknown option '{unknown}'. Try: myth --help"));
        return 2;
    }
    if has("--version") {
        println!("Mythos {}", env!("CARGO_PKG_VERSION"));
        return 0;
    }
    if has("--help") || files.is_empty() {
        println!("{HELP}");
        return if has("--help") { 0 } else { 2 };
    }
    let [file] = &files[..] else {
        say("Say one file, the one with the OLYMPUS. It can SUMMON the others");
        return 2;
    };

    let path = Path::new(file);
    let mut source = match read(path) {
        Ok(source) => source,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return say(format_args!("Can't read {file}: there is no such file")),
        Err(error) => return say(format_args!("Can't read {file}: {error}")),
    };
    let name = path.file_stem().unwrap_or_default().to_string_lossy().into_owned();
    if has("--format") {
        if let Some(tidy) = format(&name, &source).ok().filter(|tidy| *tidy != source) {
            if let Err(error) = fs::write(path, &tidy) {
                return say(format_args!("Can't write {file}: {error}"));
            }
            source = tidy;
            say(format_args!("{file}: formatted"));
        }
    }

    let folder = path.parent().unwrap_or(Path::new(""));
    let out = compile_folder(folder, &name, &source);
    let place = |other: &Name| match **other == *name {
        true => path.to_path_buf(),
        false => file_of(folder, other),
    };
    for MythError { code, file, line, col, message } in out.errors.iter().chain(&out.warnings) {
        say(format_args!("{}:{line}:{col} {}: {message}", place(file).display(), code.name()));
    }
    if !out.errors.is_empty() {
        return say(format_args!("{}, so it can't run", count(out.errors.len(), "error")));
    }
    if has("--wat") {
        println!("{}", out.wat);
    }
    if has("--compile") || !(has("--run") || has("--wat")) {
        out.steps.iter().for_each(|step| println!("{:<16}{}", step.name, step.detail));
    }
    if !has("--run") {
        return 0;
    }
    let places: Vec<PathBuf> = out.files.iter().map(place).collect();
    run_in_node(&out.wasm, &places, has("--trust")).unwrap_or_else(say)
}

fn read(path: &Path) -> std::io::Result<String> {
    let text = String::from_utf8_lossy(&fs::read(path)?).into_owned();
    // Some programs put a mark for UTF-8 in front
    Ok(text.strip_prefix('\u{feff}').map(String::from).unwrap_or(text))
}

/// "monsters.sea" is monsters/sea.myth
fn file_of(folder: &Path, name: &str) -> PathBuf {
    let mut path = folder.to_path_buf();
    path.extend(name.split('.'));
    path.as_mut_os_string().push(".myth");
    path
}

/// Compiles a file together with the ones that it needs.
fn compile_folder(folder: &Path, name: &str, source: &str) -> Output {
    let mut files: Vec<(Name, String)> = vec![];
    let add = |files: &mut Vec<(Name, String)>, other: &str| {
        let is_plain = |part: &str| !part.is_empty() && part.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-');
        if other == name || !other.split('.').all(is_plain) || files.iter().any(|(own, _)| **own == *other) {
            return false;
        }
        read(&file_of(folder, other)).map(|text| files.push((other.into(), text))).is_ok()
    };
    let make = |files: &[(Name, String)]| {
        compile(&Project { name: name.into(), source, files, clock: || 0.0 }, Settings::default())
    };
    let mut out = make(&files);
    // Every file can ask for more of them
    while out.missing.iter().filter(|other| add(&mut files, other)).count() > 0 {
        out = make(&files);
    }
    // Something can be in a file that nobody asked for, and then there is a tip
    if !out.errors.is_empty() && names(folder).iter().take(MAX_FILES).filter(|other| add(&mut files, other)).count() > 0 {
        out = make(&files);
    }
    out
}

/// The names of the .myth files in a folder, and in the folders in it.
fn names(folder: &Path) -> Vec<String> {
    let folder = if folder.as_os_str().is_empty() { Path::new(".") } else { folder };
    let items = |folder: &Path| -> Vec<(String, bool)> {
        let Ok(items) = fs::read_dir(folder) else { return vec![] };
        let mut found: Vec<_> = items.flatten().filter_map(|item| {
            Some((item.file_name().into_string().ok()?, item.file_type().ok()?.is_dir()))
        }).collect();
        found.sort();
        found
    };
    let mut found: Vec<String> = vec![];
    let inside = items(folder);
    let is_file = |(name, is_folder): &(String, bool)| (!is_folder).then(|| name.strip_suffix(".myth").map(String::from)).flatten();
    found.extend(inside.iter().filter_map(is_file));
    for (name, _) in inside.iter().filter(|(name, is_folder)| *is_folder && name != "node_modules").take(MAX_FILES) {
        found.extend(items(&folder.join(name)).iter().filter_map(is_file).map(|file| format!("{name}.{file}")));
    }
    found
}

fn run_in_node(wasm: &[u8], places: &[PathBuf], trust: bool) -> Result<u8, String> {
    // Node only takes files, so they are in a folder of their own for a moment
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |time| time.as_nanos());
    let folder = std::env::temp_dir().join(format!("myth-{}-{now}", std::process::id()));
    let trouble = |error: std::io::Error| format!("Can't use the folder {}: {error}", folder.display());
    fs::create_dir(&folder).map_err(trouble)?;
    let ended = (|| {
        let runner = folder.join("runner");
        fs::create_dir(&runner).map_err(trouble)?;
        for (name, text) in RUNNER {
            fs::write(runner.join(name), text).map_err(trouble)?;
        }
        let program = folder.join("program.wasm");
        fs::write(&program, wasm).map_err(trouble)?;
        let mut node = Command::new("node");
        node.arg(runner.join("start.mjs"));
        if trust {
            node.arg("--trust");
        }
        node.arg(program).args(places).status().map_err(|error| match error.kind() {
            std::io::ErrorKind::NotFound => "Running a program needs Node.js, from https://nodejs.org".into(),
            _ => format!("Node.js could not start: {error}"),
        })
    })();
    let _ = fs::remove_dir_all(&folder);
    Ok(ended?.code().map_or(130, |code| code as u8))
}
