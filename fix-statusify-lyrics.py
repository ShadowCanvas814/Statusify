"""Apply the withdrawn-provider cache fix to a Statusify source checkout."""
from pathlib import Path
import sys

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
p = root / 'src-tauri/src/db.rs'
raw = p.read_bytes()
s = raw.decode('utf-8').replace('\r\n', '\n')
start = s.index('/// Saved lyrics from the withdrawn source')
end = s.index('\nimpl Store', start)
s = s[:start] + '''/// Discard cached sheets from the withdrawn source, including pinned copies.
/// Capitalization cannot reliably distinguish backwards lyrics from valid ones.
/// Supported providers can replace these sheets without losing play history.
fn drop_withdrawn_lyrics(db: &Connection) -> rusqlite::Result<()> {
    let n = db.execute("DELETE FROM lyrics WHERE source LIKE 'Spicy%'", [])?;
    let pins = db.execute("DELETE FROM lyric_pins WHERE source LIKE 'Spicy%'", [])?;
    if n + pins > 0 {
        crate::log(&format!("Forgot {n} cached and {pins} pinned sheets from the withdrawn lyrics source"));
    }
    Ok(())
}
''' + s[end:]

def replace(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit(f'Unexpected source layout: {old[:80]}')
    s = s.replace(old, new, 1)

replace('drop_reversed(&db)', 'drop_withdrawn_lyrics(&db)')
replace('fn backwards_lyrics_of_the_withdrawn_source_are_forgotten_and_the_rest_kept()', 'fn cached_lyrics_of_the_withdrawn_source_are_forgotten_and_other_sources_kept()')
replace('("early", &bad, "Spicy · preloaded"),', '''("early", &bad, "Spicy · preloaded"),
            ("fallback", &good, "Spotify (Spicy fallback)"),''')
replace('            s.save_lyrics(uri, &Lyrics { mode: "synced".into(), synced: lines.clone(), plain: vec![], source: source.into() }).unwrap();', '''            let sheet = Lyrics { mode: "synced".into(), synced: lines.clone(), plain: vec![], source: source.into() };
            s.save_lyrics(uri, &sheet).unwrap();
            s.set_pin(uri, &sheet).unwrap();''')
replace('let kept: Vec<&str> = ["good", "bad", "early", "other"].into_iter().filter(|u| s.cached(u).is_some()).collect();\n        assert_eq!(kept, ["good", "other"]);', '''let uris = ["good", "bad", "early", "other", "fallback"];
        let kept: Vec<&str> = uris.into_iter().filter(|u| s.cached(u).is_some()).collect();
        assert_eq!(kept, ["other", "fallback"]);
        let pinned: Vec<&str> = uris.into_iter().filter(|u| s.pinned(u).is_some()).collect();
        assert_eq!(pinned, ["other", "fallback"]);''')
p.write_bytes(s.replace('\n', '\r\n' if b'\r\n' in raw else '\n').encode('utf-8'))
print(f'Patched {p}. Review git diff and run the Rust tests before release.')
