use crate::error::Result;

pub(super) fn valid_name<'a>(old: &str, new: &str, listed: impl Iterator<Item = &'a str>) -> bool {
    fn extension(name: &str) -> Option<&str> {
        name.rsplit_once('.')
            .filter(|(stem, _)| !stem.is_empty())
            .map(|(_, ext)| ext)
    }
    if new.is_empty()
        || new.len() > 255
        || new.starts_with('.')
        || new
            .chars()
            .any(|c| c.is_control() || matches!(c, '/' | ':' | '\u{2028}' | '\u{2029}'))
        || old == new
        || extension(old) != extension(new)
    {
        return false;
    }
    let folded = new.to_lowercase();
    let mut found = false;
    for name in listed {
        if name == old {
            if found {
                return false;
            }
            found = true;
        } else if name.to_lowercase() == folded {
            return false;
        }
    }
    found
}

pub(super) fn near_item(item: [f64; 4], editor: [f64; 4]) -> bool {
    let [x, y, w, h] = item;
    let [ex, ey, ew, eh] = editor;
    item.into_iter().chain(editor).all(f64::is_finite)
        && [w, h, ew, eh].into_iter().all(|size| size > 0.)
        && ex < x + w
        && ex + ew > x
        && ey < y + h + 32.
        && ey + eh > y - 8.
}

pub(super) trait Editor {
    fn wait_for_old_name(&mut self) -> Result<()>;
    fn select_all(&mut self) -> Result<()>;
    fn type_name(&mut self) -> Result<()>;
    fn commit_if_new_name(&mut self) -> Result<()>;
    fn escape(&mut self) -> Result<()>;
}

// Return has already been posted. Cleanup can still reach the pinned PID
// after cancellation, so a partially typed name is never committed here.
pub(super) fn finish(editor: &mut impl Editor) -> Result<()> {
    let result = (|| {
        editor.wait_for_old_name()?;
        editor.select_all()?;
        editor.type_name()?;
        editor.commit_if_new_name()
    })();
    if result.is_err() {
        editor.escape()?;
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn validates_name_and_observed_collisions() {
        let old = "report.txt";
        for new in [
            "",
            "report.txt",
            ".cover.txt",
            "a/b.txt",
            "a:b.txt",
            "a\n.txt",
            "a\u{2028}.txt",
            "a",
            "a.TXT",
            "a.jpg",
            "ARCHIVE.txt",
        ] {
            assert!(
                !valid_name(old, new, [old, "archive.txt"].into_iter()),
                "{new:?}"
            );
        }
        assert!(valid_name(old, "REPORT.txt", [old].into_iter()));
        assert!(valid_name("report", "資料", ["report"].into_iter()));
        assert!(!valid_name(old, "cover.txt", [old, old].into_iter()));
        assert!(!valid_name(
            old,
            &format!("{}.txt", "é".repeat(126)),
            [old].into_iter()
        ));
        assert!(valid_name(
            old,
            &format!("{}.txt", "a".repeat(251)),
            [old].into_iter()
        ));
    }

    #[test]
    fn editor_must_be_next_to_the_item() {
        let item = [20., 40., 90., 20.];
        assert!(near_item(item, [30., 60., 100., 20.]));
        assert!(!near_item(item, [120., 60., 100., 20.]));
        assert!(!near_item(item, [30., 120., 100., 20.]));
        assert!(!near_item(item, [f64::NAN, 60., 100., 20.]));
    }

    #[test]
    fn editor_mismatch_and_cancellation_escape_without_committing() {
        struct FakeEditor {
            old_matches: bool,
            active_at_commit: bool,
            actions: Vec<&'static str>,
        }
        impl Editor for FakeEditor {
            fn wait_for_old_name(&mut self) -> Result<()> {
                if !self.old_matches {
                    bail!("target_changed")
                }
                Ok(())
            }
            fn select_all(&mut self) -> Result<()> {
                self.actions.push("select");
                Ok(())
            }
            fn type_name(&mut self) -> Result<()> {
                self.actions.push("type");
                Ok(())
            }
            fn commit_if_new_name(&mut self) -> Result<()> {
                if !self.active_at_commit {
                    bail!("cancelled")
                }
                self.actions.push("commit");
                Ok(())
            }
            fn escape(&mut self) -> Result<()> {
                self.actions.push("escape");
                Ok(())
            }
        }
        for (matches, active, actions) in [
            (false, true, vec!["escape"]),
            (true, false, vec!["select", "type", "escape"]),
            (true, true, vec!["select", "type", "commit"]),
        ] {
            let mut editor = FakeEditor {
                old_matches: matches,
                active_at_commit: active,
                actions: vec![],
            };
            assert_eq!(finish(&mut editor).is_ok(), matches && active);
            assert_eq!(editor.actions, actions);
        }
    }
}
