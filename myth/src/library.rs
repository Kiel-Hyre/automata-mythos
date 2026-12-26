//! The files every program can SUMMON without having them. They are written in
//! Mythos, in the folder library/. One in a folder in there has a dot in its
//! name: library/std/files.myth is "std.files".
//!
//! A QUEST without a block, like ``QUEST read(SONG path) REWARD SONG;``, is
//! something that Mythos can't say itself. Some are instructions of
//! WebAssembly, see the end of runtime.txt. The others are done by the computer
//! that runs the program. One without a ?? comment is only for the other QUESTs
//! in its file.

const FILES: [(&str, &str); 10] = [
    ("basics", include_str!("../library/basics.myth")),
    ("std.files", include_str!("../library/std/files.myth")),
    ("std.http", include_str!("../library/std/http.myth")),
    ("std.json", include_str!("../library/std/json.myth")),
    ("std.list", include_str!("../library/std/list.myth")),
    ("std.math", include_str!("../library/std/math.myth")),
    ("std.os", include_str!("../library/std/os.myth")),
    ("std.random", include_str!("../library/std/random.myth")),
    ("std.string", include_str!("../library/std/string.myth")),
    ("std.time", include_str!("../library/std/time.myth")),
];

pub const BASICS: &str = "basics";

/// Part of basics.myth, but built into the compiler because they work on more
/// than one type: name, how many values, what they can be
pub const NATIVE: [(&str, usize, &str); 4] = [
    ("MEASURE", 1, "a SONG or an array"),
    ("LEAST", 2, "GOLD or SILVER"),
    ("GREATEST", 2, "GOLD or SILVER"),
    ("ABSOLUTE", 1, "GOLD or SILVER"),
];

pub fn names() -> impl Iterator<Item = &'static str> {
    FILES.iter().map(|(name, _)| *name)
}

pub fn source(file: &str) -> Option<&'static str> {
    FILES.iter().find(|(name, _)| *name == file).map(|(_, source)| *source)
}

/// Every QUEST with a comment, with the file it is in
fn quests() -> impl Iterator<Item = (&'static str, &'static str)> {
    FILES.iter().flat_map(|(file, source)| {
        source.lines().zip(source.lines().skip(1))
            .filter(|(comment, _)| comment.starts_with("??"))
            .filter_map(|(_, line)| line.strip_prefix("QUEST "))
            .map(move |line| (name_at_start(line), *file))
    })
}

fn name_at_start(line: &str) -> &str {
    line.split(|c: char| c != '_' && !c.is_alphanumeric()).next().unwrap_or("")
}

/// The names of the QUESTs in files outside a folder, like SUM
pub fn plain_quests() -> impl Iterator<Item = &'static str> {
    quests().filter(|(_, file)| !file.contains('.')).map(|(name, _)| name)
        .chain(NATIVE.iter().map(|(name, _, _)| *name))
}

/// Where a QUEST of the library is, for telling people what to SUMMON
pub fn file_with(quest: &str) -> Option<&'static str> {
    if plain_quests().any(|name| name == quest) {
        return Some(BASICS);
    }
    // When two files have it, the last one
    quests().filter(|(name, _)| *name == quest).last().map(|(_, file)| file)
}
