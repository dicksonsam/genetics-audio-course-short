// The playback rules: which episode is loaded, where it resumes, when progress is saved and when an episode counts
// as finished. It drives a media element through a small interface (src, load, play, pause, currentTime, duration,
// readyState, playbackRate), so tests can pass a fake one. app.js forwards the audio element's events to it.

import {
  isFinished,
  loadState,
  nextEpisode,
  nextSpeed,
  previousEpisode,
  resumeTarget,
  saveState,
  startPosition,
} from "./progress.js";

export const BACK_SECONDS = 15;
export const FORWARD_SECONDS = 30;

const SAVE_EVERY_SECONDS = 5;
// A resume position counts as reached when playback is within this many seconds of it.
const RESUME_TOLERANCE_SECONDS = 2;
// After this many attempts the resume position is abandoned, so a file that cannot be seeked still plays and saves.
export const MAX_RESUME_ATTEMPTS = 25;
const HAVE_METADATA = 1;

export class Player {
  /**
   * @param media    the audio element, or a stand-in with the same properties
   * @param storage  localStorage, or a stand-in with getItem/setItem
   * @param episodes the course's episodes in order, each with number, audio and seconds
   */
  constructor({ media, storage, episodes }) {
    this.media = media;
    this.storage = storage;
    this.episodes = episodes;
    this.state = loadState(storage);
    this.current = null;
    // The position to resume from, held until the media element is confirmed to be there. Browsers (Safari on
    // iOS in particular) can ignore a seek made before the audio is seekable, and saving progress before the seek
    // lands would overwrite the stored position with zero.
    this.pendingStart = null;
    this.resumeAttempts = 0;
    this.lastSavedAt = 0;
    // Set when the audio could not be loaded or broke off, so the next Play loads it again.
    this.loadFailed = false;
  }

  /** The episode to show when the page opens, loaded but not playing. Returns it, or null for an empty course. */
  openAtResumePoint() {
    const target = resumeTarget(this.episodes, this.state);
    if (target) this.select(target, { play: false });
    return target;
  }

  /** Loads an episode at its saved position, and optionally starts it. */
  select(episode, { play }) {
    this.remember();
    this.current = episode;
    this.state.current = episode.number;
    this.loadFailed = false;
    const start = startPosition(episode, this.state);
    this.pendingStart = start > 0 ? start : null;
    this.resumeAttempts = 0;
    this.lastSavedAt = start;
    this.save();
    // The #t= fragment asks the browser to start there itself; applyPendingStart covers browsers that ignore it.
    this.media.src = start > 0 ? `${episode.audio}#t=${Math.floor(start)}` : episode.audio;
    this.media.load();
    this.applySpeed();
    if (play) this.play();
  }

  play() {
    if (!this.current) return;
    if (this.loadFailed) {
      // The element is in an error state and play() alone would do nothing, so load the episode afresh. select()
      // resumes from the last saved position.
      this.current = this.reloadTarget();
      this.select(this.current, { play: true });
      return;
    }
    const started = this.media.play();
    // A browser may refuse to start playback (for example from the background); the episode stays loaded.
    if (started && typeof started.catch === "function") started.catch(() => {});
  }

  togglePlay() {
    if (!this.current) return;
    // After a failed load the element may still claim to be playing; Play must retry either way.
    if (this.media.paused || this.loadFailed) this.play();
    else this.media.pause();
  }

  /**
   * Moves the media element to the resume position if it is not there yet. Called on every event that might mean
   * the element has become seekable (metadata, canplay, playing, seeked, timeupdate).
   */
  applyPendingStart() {
    if (this.pendingStart === null || this.media.readyState < HAVE_METADATA) return;
    const target = Math.min(this.pendingStart, Math.max(0, this.duration() - 1));
    if (Math.abs(this.media.currentTime - target) <= RESUME_TOLERANCE_SECONDS) {
      this.pendingStart = null;
      return;
    }
    this.resumeAttempts += 1;
    if (this.resumeAttempts > MAX_RESUME_ATTEMPTS) {
      this.pendingStart = null;
      return;
    }
    try {
      this.media.currentTime = target;
    } catch {
      // Not seekable yet; a later event tries again.
    }
  }

  /**
   * The audio failed to load, or the connection dropped part-way. The position reached is kept (a failed element
   * may report zero afterwards), and the next play() reloads the file.
   */
  onError() {
    if (!this.current) return;
    this.loadFailed = true;
    this.pendingStart = this.state.positions[this.current.number] ?? null;
  }

  /** The episode to reload after a failure; cleared first so select() does not save the failed element's time. */
  reloadTarget() {
    const episode = this.current;
    this.current = null;
    return episode;
  }

  /** Playback started. Playing a finished episode is a relisten, so its tick is cleared and progress restarts. */
  onPlay() {
    if (this.current && this.state.finished[this.current.number]) {
      delete this.state.finished[this.current.number];
      this.state.positions[this.current.number] = this.position();
      this.save();
    }
    this.applySpeed();
  }

  /** Playback advanced. Saves every few seconds. */
  onTimeUpdate() {
    this.applyPendingStart();
    if (this.pendingStart !== null) return;
    if (Math.abs(this.media.currentTime - this.lastSavedAt) >= SAVE_EVERY_SECONDS) this.remember();
  }

  /** The episode played to its end: mark it finished and start the next. Returns the next episode or null. */
  onEnded() {
    if (!this.current) return null;
    const ended = this.current;
    this.state.finished[ended.number] = true;
    this.state.positions[ended.number] = 0;
    this.pendingStart = null;
    this.current = null; // so select() does not save the ended episode's final position over the reset above
    this.save();
    const next = nextEpisode(this.episodes, ended.number);
    if (next) {
      this.select(next, { play: true });
    } else {
      this.current = ended;
    }
    return next;
  }

  /** Stores the current position, and marks the episode finished once the listener is near its end. */
  remember() {
    if (!this.current || this.pendingStart !== null || this.media.readyState < HAVE_METADATA) return;
    const position = this.media.currentTime;
    this.lastSavedAt = position;
    this.state.positions[this.current.number] = position;
    if (isFinished(position, this.duration())) this.state.finished[this.current.number] = true;
    this.save();
  }

  seekBy(seconds) {
    this.seekTo(this.position() + seconds);
  }

  /** Moves to a position, before or after the audio has loaded. */
  seekTo(seconds) {
    if (!this.current || !Number.isFinite(seconds)) return;
    const target = Math.min(Math.max(0, seconds), Math.max(0, this.duration() - 1));
    this.pendingStart = target;
    this.resumeAttempts = 0;
    this.state.positions[this.current.number] = target;
    this.lastSavedAt = target;
    this.save();
    // A deliberate seek is always sent to the media element, however short: applyPendingStart alone would treat
    // a target within its tolerance as already reached. It then confirms the seek, or keeps retrying.
    if (this.media.readyState >= HAVE_METADATA) {
      try {
        this.media.currentTime = target;
      } catch {
        // Not seekable yet; applyPendingStart retries on later events.
      }
    }
    this.applyPendingStart();
  }

  skipToNext() {
    const next = this.current && nextEpisode(this.episodes, this.current.number);
    if (next) this.select(next, { play: true });
  }

  skipToPrevious() {
    const previous = this.current && previousEpisode(this.episodes, this.current.number);
    if (previous) this.select(previous, { play: true });
  }

  /** The listener's position: the resume target while it is still being applied, otherwise the media's own. */
  position() {
    if (this.pendingStart !== null) return this.pendingStart;
    return this.media.readyState >= HAVE_METADATA ? this.media.currentTime : 0;
  }

  /** The episode's length: from the media once known, otherwise from the episode index. */
  duration() {
    const known = this.media.duration;
    if (Number.isFinite(known) && known > 0) return known;
    return this.current ? this.current.seconds : 0;
  }

  cycleSpeed() {
    this.state.speed = nextSpeed(this.state.speed);
    this.save();
    this.applySpeed();
    return this.state.speed;
  }

  /** Sets the rate on the element. Loading a file resets the rate to the default, so both are set. */
  applySpeed() {
    this.media.defaultPlaybackRate = this.state.speed;
    this.media.playbackRate = this.state.speed;
  }

  save() {
    saveState(this.storage, this.state);
  }
}
