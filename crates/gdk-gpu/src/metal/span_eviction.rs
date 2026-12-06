/// Selects spans eligible for background eviction:
/// 1. Any span strictly contained inside another span in `entries` once unused
///    for at least 4 frames (owned) or 30 frames (virtual).
/// 2. Cold owned spans unused for at least `min_age` frames when total
///    remaining owned spans exceed `owned_bytes_limit` or `owned_count_limit`.
pub(crate) fn select_evictable_spans(
    entries: &[(usize, usize, bool, u64)],
    frame: u64,
    min_age: u64,
    owned_bytes_limit: u64,
    owned_count_limit: usize,
    max_evict: usize,
    mut can_evict: impl FnMut((usize, usize)) -> bool,
) -> Vec<(usize, usize)> {
    if entries.is_empty() || max_evict == 0 {
        return Vec::new();
    }
    let mut sorted: Vec<(usize, usize, bool, u64)> = entries.to_vec();
    sorted.sort_unstable_by(|a, b| a.0.cmp(&b.0).then_with(|| b.1.cmp(&a.1)));
    let mut out: Vec<(usize, usize)> = Vec::new();
    let mut live_owned: Vec<(u64, usize, usize)> = Vec::new();
    let mut owned_bytes = 0u64;
    let mut rem_count = 0;
    let mut max_end = 0usize;
    for &(s, l, owned, last_used) in &sorted {
        let end = s.saturating_add(l);
        let age = frame.saturating_sub(last_used);
        let subsumed = end <= max_end && age >= if owned { 4 } else { 30 };
        max_end = max_end.max(end);
        if subsumed {
            if can_evict((s, l)) {
                out.push((s, l));
                if out.len() == max_evict {
                    return out;
                }
                continue;
            }
        } else if owned && age >= min_age {
            live_owned.push((last_used, s, l));
        }
        if owned {
            owned_bytes = owned_bytes.saturating_add(l as u64);
            rem_count += 1;
        }
    }
    if owned_bytes > owned_bytes_limit || rem_count > owned_count_limit {
        live_owned.sort_unstable();
        for (_, s, l) in live_owned {
            if out.len() >= max_evict
                || (owned_bytes <= owned_bytes_limit && rem_count <= owned_count_limit)
            {
                break;
            }
            if can_evict((s, l)) {
                out.push((s, l));
                owned_bytes = owned_bytes.saturating_sub(l as u64);
                rem_count -= 1;
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::select_evictable_spans;

    #[test]
    fn select_evictable_spans_picks_subsumed_and_oldest_cold_owned_spans() {
        let entries = [
            // Subsumed owned span (covered by 0x1000..+0x4000), age 10 >= 4 -> evict.
            (0x1000, 0x2000, true, 190),
            // Enclosing owned span (fresh), age 1 -> keep.
            (0x1000, 0x4000, true, 199),
            // Subsumed virtual span, age 10 < 30 -> keep; age 40 >= 30 -> evict.
            (0x2000, 0x1000, false, 190),
            (0x3000, 0x1000, false, 160),
            // Cold standalone owned spans exceeding byte limit (0x1000 each, limit 0x5000).
            (0x10_0000, 0x2000, true, 10),
            (0x20_0000, 0x2000, true, 15),
            (0x30_0000, 0x2000, true, 195), // fresh (< min_age 180) -> keep
        ];
        let picked = select_evictable_spans(&entries, 200, 180, 0x5000, 10, 64, |_| true);
        assert_eq!(
            picked,
            vec![
                (0x1000, 0x2000),
                (0x3000, 0x1000),
                (0x10_0000, 0x2000),
                (0x20_0000, 0x2000)
            ]
        );
    }

    #[test]
    fn live_subsumed_spans_do_not_starve_cold_owned_spans() {
        let entries = [
            (0x1000, 0x4000, false, 199),
            (0x2000, 0x1000, true, 10), // subsumed but still referenced
            (0x3000, 0x1000, true, 20), // subsumed but still referenced
            (0x6000, 0x1000, true, 5),  // cold but still referenced
            (0x8000, 0x1000, true, 10), // oldest unreferenced span
            (0xa000, 0x1000, true, 15), // budget exhausted before this span
            (0xc000, 0x1000, true, 199),
        ];
        let can_evict = |(start, _)| !matches!(start, 0x2000 | 0x3000 | 0x6000);
        let picked = select_evictable_spans(&entries, 200, 180, 0x3000, 8, 1, can_evict);
        assert_eq!(picked, vec![(0x8000, 0x1000)]);
    }
}
