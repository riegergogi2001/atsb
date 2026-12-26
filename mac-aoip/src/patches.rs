// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Remembers what our inputs are subscribed to: on an audio network that is the business of the receiver, and a controller expects it to be there after a restart. A line for each
//! input: number, channel, unit, with tabs between.
use crate::device::MOST;
use std::path::{Path, PathBuf};

/// Channel and unit of each input.
pub type Patches = [Option<(String, String)>; MOST];
/// None at all.
pub const NONE: Patches = [const { None }; MOST];

/// Where they are kept for the unit `name`; None without a home.
pub fn file(name: &str) -> Option<PathBuf> { Some(PathBuf::from(std::env::var_os("HOME")?).join("Library/Application Support/ATSB AoIP").join(format!("{name}.patches"))) }

/// What is in the file; nothing if there is none.
pub fn load(file: &Path) -> Patches {
    let mut p = NONE;
    for line in std::fs::read_to_string(file).unwrap_or_default().lines() {
        if let [n, channel, unit] = line.split('\t').collect::<Vec<_>>()[..] {
            if let Some(p) = n.parse::<usize>().ok().and_then(|n| p.get_mut(n.wrapping_sub(1))) { *p = Some((channel.into(), unit.into())); }
        }
    }
    p
}

/// Writes them, whole or not at all.
pub fn save(file: &Path, p: &Patches) -> std::io::Result<()> {
    let text: String = p.iter().enumerate().filter_map(|(i, p)| p.as_ref().map(|(c, u)| format!("{}\t{c}\t{u}\n", i + 1))).collect();
    if let Some(d) = file.parent() { std::fs::create_dir_all(d)?; }
    crate::settings::whole(file, &text)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn what_was_saved_is_there_again() {
        let f = std::env::temp_dir().join(format!("atsb-patches-{}", std::process::id())).join("x.patches");
        assert_eq!(load(&f), NONE);
        let p: Patches = std::array::from_fn(|i| match i { 0 => Some(("Kick in".into(), "SD16-1".into())), 15 => Some(("03".into(), "Desk".into())), _ => None });
        save(&f, &p).unwrap();
        assert_eq!(load(&f), p);
        std::fs::write(&f, "65\ta\tb\n0\ta\tb\nnonsense\n2\tc\td").unwrap();
        assert_eq!(load(&f).into_iter().flatten().collect::<Vec<_>>(), [("c".into(), "d".into())]);
        std::fs::remove_dir_all(f.parent().unwrap()).unwrap();
    }
}
