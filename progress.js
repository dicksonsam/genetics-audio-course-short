// Listening progress: what is stored, and the decisions made from it. No DOM access, so it can be tested in Node.

export const STORAGE_KEY = "genetics-by-ear-short:v1";
export const SPEEDS = [1, 1.2, 1.4, 1.6, 1.8, 2, 0.8];

// An episode counts as finished this close to its end, so stopping during the closing pause still completes it.
const FINISH_MARGIN_SECONDS = 20;

/** A fresh state for a first visit. */
export function emptyState() {
  return { current: null, speed: 1, positions: {}, finished: {} };
}

/**
 * Reads saved state, tolerating anything a browser might hand back: nothing, malformed JSON, or values of the
 * wrong type. Bad parts are dropped rather than trusted, because a broken value here would stop playback.
 */
export function loadState(storage) {
  const state = emptyState();
  let raw;
  try {
    raw = JSON.parse(storage.getItem(STORAGE_KEY) ?? "null");
  } catch {
    return state;
  }
  if (!isPlainObject(raw)) return state;
  if (Number.isInteger(raw.current)) state.current = raw.current;
  if (SPEEDS.includes(raw.speed)) state.speed = raw.speed;
  for (const [number, seconds] of Object.entries(isPlainObject(raw.positions) ? raw.positions : {})) {
    if (Number.isFinite(seconds) && seconds >= 0) state.positions[number] = seconds;
  }
  for (const [number, done] of Object.entries(isPlainObject(raw.finished) ? raw.finished : {})) {
    if (done === true) state.finished[number] = true;
  }
  return state;
}

/** True for a JSON object, false for null, arrays and primitives. */
function isPlainObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

/** Saves state. A full or unavailable store (private browsing) is ignored: playback matters more than memory. */
export function saveState(storage, state) {
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Nothing useful to do; the session continues without persistence.
  }
}

/** True when a position is close enough to the end to count the episode as finished. */
export function isFinished(position, duration) {
  return Number.isFinite(duration) && duration > 0 && position >= duration - FINISH_MARGIN_SECONDS;
}

/** The episode after the given one in course order, or null at the end. */
export function nextEpisode(episodes, number) {
  const index = episodes.findIndex((e) => e.number === number);
  return index >= 0 && index + 1 < episodes.length ? episodes[index + 1] : null;
}

/** The episode before the given one, or null at the start. */
export function previousEpisode(episodes, number) {
  const index = episodes.findIndex((e) => e.number === number);
  return index > 0 ? episodes[index - 1] : null;
}

/**
 * Which episode to show when the page opens: the one last played if it is unfinished, otherwise the first
 * unfinished episode, otherwise the first episode (the whole course has been heard).
 */
export function resumeTarget(episodes, state) {
  if (episodes.length === 0) return null;
  const last = episodes.find((e) => e.number === state.current);
  if (last && !state.finished[last.number]) return last;
  return episodes.find((e) => !state.finished[e.number]) ?? episodes[0];
}

/** Where to start an episode: the saved position, or the beginning if it was finished (a relisten). */
export function startPosition(episode, state) {
  if (state.finished[episode.number]) return 0;
  const saved = state.positions[episode.number] ?? 0;
  return isFinished(saved, episode.seconds) ? 0 : saved;
}

/** The speed after the current one in the cycle. */
export function nextSpeed(speed) {
  const index = SPEEDS.indexOf(speed);
  return SPEEDS[(index + 1) % SPEEDS.length];
}

/** Seconds as m:ss or h:mm:ss. */
export function formatTime(seconds) {
  const total = Math.max(0, Math.floor(Number.isFinite(seconds) ? seconds : 0));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = String(total % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

/** Seconds as a rough spoken length: "14 min" or "5 h 20 min". */
export function formatLength(seconds) {
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  const rest = minutes % 60;
  return rest === 0 ? `${Math.floor(minutes / 60)} h` : `${Math.floor(minutes / 60)} h ${rest} min`;
}

/** Counts finished episodes and the listening time left, counting part-heard episodes from their saved position. */
export function courseProgress(episodes, state) {
  let finished = 0;
  let remaining = 0;
  for (const episode of episodes) {
    if (state.finished[episode.number]) {
      finished += 1;
    } else {
      remaining += Math.max(0, episode.seconds - (state.positions[episode.number] ?? 0));
    }
  }
  return { finished, total: episodes.length, remainingSeconds: remaining };
}

/** How far through an episode the listener is, from 0 to 1. */
export function episodeFraction(episode, state) {
  if (state.finished[episode.number]) return 1;
  if (!(episode.seconds > 0)) return 0;
  return Math.min(1, (state.positions[episode.number] ?? 0) / episode.seconds);
}
