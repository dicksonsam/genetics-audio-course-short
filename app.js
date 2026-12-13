// The player page: draws the episode list and controls, and forwards the audio element's events to the Player,
// which holds the playback rules (player.js).

import { BACK_SECONDS, FORWARD_SECONDS, Player } from "./player.js";
import { courseProgress, episodeFraction, formatLength, formatTime } from "./progress.js";

const $ = (id) => document.getElementById(id);
const audio = $("audio");

let course = null;
let player = null;
let dragging = false; // the listener is moving the seek slider, so playback must not move it back

start();

async function start() {
  try {
    const response = await fetch("episodes.json", { cache: "no-cache" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    course = await response.json();
  } catch (error) {
    const message = $("load-error");
    message.textContent = `The episode list could not be loaded (${error.message}). Check your connection and reload.`;
    message.hidden = false;
    return;
  }
  $("course-title").textContent = course.title;
  $("course-subtitle").textContent = course.subtitle;
  document.title = course.title;
  setUpPodcastLinks();

  player = new Player({ media: audio, storage: browserStorage(), episodes: course.episodes });
  drawEpisodes();
  bindControls();
  bindAudio();
  if (player.openAtResumePoint()) showEpisode();
  // Ask the browser not to clear saved progress under storage pressure. Refusal is fine.
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
}

/**
 * localStorage, or a stand-in that remembers nothing. Some browsers throw on the mere mention of localStorage when
 * site data is blocked; the course should still play, just without saved progress.
 */
function browserStorage() {
  try {
    return window.localStorage;
  } catch {
    return { getItem: () => null, setItem: () => {} };
  }
}

function setUpPodcastLinks() {
  $("feed-url").textContent = course.feed;
  // Apple Podcasts follows a feed when opened with the podcast:// scheme in place of https://.
  $("apple-link").href = course.feed.replace(/^https?:/, "podcast:");
  $("copy-feed").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(course.feed);
      $("copy-feed").textContent = "Copied";
      setTimeout(() => {
        $("copy-feed").textContent = "Copy";
      }, 2000);
    } catch {
      // Clipboard access can be refused; selecting the text lets the listener copy it by hand.
      window.getSelection().selectAllChildren($("feed-url"));
    }
  });
}

function drawEpisodes() {
  const container = $("episodes");
  container.replaceChildren();
  for (const part of course.parts) {
    const episodes = course.episodes.filter((e) => e.part === part.number);
    if (episodes.length === 0) continue;
    const heading = document.createElement("h2");
    heading.textContent = `Part ${part.number}: ${part.title}`;
    const list = document.createElement("ul");
    list.className = "episode-list";
    for (const episode of episodes) {
      const item = document.createElement("li");
      item.append(episodeButton(episode));
      list.append(item);
    }
    container.append(heading, list);
  }
  refreshProgress();
}

function episodeButton(episode) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "episode";
  button.dataset.number = episode.number;
  button.append(
    span("number", `${episode.number}.`),
    span("title", episode.title),
    span("length", formatLength(episode.seconds)),
    span("description", episode.description),
  );
  const bar = span("bar", "");
  bar.append(document.createElement("span"));
  button.append(bar);
  button.addEventListener("click", () => {
    if (player.current && player.current.number === episode.number) {
      player.togglePlay();
    } else {
      player.select(episode, { play: true });
      showEpisode();
    }
  });
  return button;
}

function span(className, text) {
  const element = document.createElement("span");
  element.className = className;
  element.textContent = text;
  return element;
}

/** Updates every row's bar and tick, the highlighted row and the course total from the saved state. */
function refreshProgress() {
  const state = player.state;
  for (const button of document.querySelectorAll(".episode")) {
    const episode = course.episodes.find((e) => e.number === Number(button.dataset.number));
    const finished = Boolean(state.finished[episode.number]);
    button.querySelector(".bar span").style.width = `${Math.round(episodeFraction(episode, state) * 100)}%`;
    button.classList.toggle("finished", finished);
    button.querySelector(".length").setAttribute(
      "aria-label",
      `${formatLength(episode.seconds)}${finished ? ", finished" : ""}`,
    );
    if (player.current && player.current.number === episode.number) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  }
  const progress = courseProgress(course.episodes, state);
  const summary =
    progress.finished === progress.total
      ? `All ${progress.total} episodes finished`
      : `${progress.finished} of ${progress.total} finished · ${formatLength(progress.remainingSeconds)} left`;
  // The line is announced by screen readers when it changes, so it is only written when the words differ.
  if ($("course-progress").textContent !== summary) $("course-progress").textContent = summary;
}

/** Shows the episode the player has just loaded: title, slider range, lock-screen details, transcript. */
function showEpisode() {
  const episode = player.current;
  $("player").hidden = false;
  showTitle();
  $("seek").max = Math.floor(episode.seconds);
  showTime();
  showSpeed();
  describeToSystem(episode);
  refreshProgress();
  if (!$("transcript").hidden) openTranscript();
}

function showTitle() {
  $("now-playing").textContent = `${player.current.number}. ${player.current.title}`;
}

function bindControls() {
  $("play").addEventListener("click", () => player.togglePlay());
  $("back").addEventListener("click", () => seekBy(-BACK_SECONDS));
  $("forward").addEventListener("click", () => seekBy(FORWARD_SECONDS));
  $("speed").addEventListener("click", () => {
    player.cycleSpeed();
    showSpeed();
  });
  $("show-transcript").addEventListener("click", openTranscript);
  $("close-transcript").addEventListener("click", closeTranscript);

  const seek = $("seek");
  seek.addEventListener("input", () => {
    dragging = true;
    showTime(Number(seek.value));
  });
  seek.addEventListener("change", () => {
    dragging = false;
    player.seekTo(Number(seek.value));
    afterSeek();
  });
  // `change` does not fire when the slider is released where it started, so end the drag on release as well.
  for (const event of ["pointerup", "touchend", "blur"]) {
    seek.addEventListener(event, () => {
      dragging = false;
    });
  }

  // Position is otherwise saved every few seconds; saving here covers the page being closed or put in the background.
  document.addEventListener("visibilitychange", () => player.remember());
  window.addEventListener("pagehide", () => player.remember());
}

function bindAudio() {
  for (const event of ["loadedmetadata", "canplay", "seeked"]) {
    audio.addEventListener(event, () => {
      player.applyPendingStart();
      showTime();
      updateSystemPosition();
    });
  }
  audio.addEventListener("play", () => {
    player.onPlay();
    showPlaying(true);
    refreshProgress();
  });
  audio.addEventListener("playing", () => {
    showTitle(); // clears a "could not load audio" note once a retry succeeds
    player.applyPendingStart();
    player.applySpeed(); // some WebKit versions reset the rate when playback actually starts
    updateSystemPosition();
  });
  audio.addEventListener("pause", () => {
    showPlaying(false);
    player.remember();
    refreshProgress();
    updateSystemPosition();
  });
  audio.addEventListener("ratechange", updateSystemPosition);
  audio.addEventListener("timeupdate", () => {
    const savedBefore = player.lastSavedAt;
    player.onTimeUpdate();
    showTime();
    if (player.lastSavedAt !== savedBefore) {
      refreshProgress();
      updateSystemPosition();
    }
  });
  audio.addEventListener("ended", () => {
    const next = player.onEnded();
    if (next) showEpisode();
    else refreshProgress();
  });
  audio.addEventListener("error", () => {
    if (!player.current || !audio.getAttribute("src")) return;
    player.onError();
    $("now-playing").textContent = `${player.current.number}. ${player.current.title} — could not load audio. Press Play to retry`;
    showPlaying(false);
  });
}

function seekBy(seconds) {
  player.seekBy(seconds);
  afterSeek();
}

function afterSeek() {
  showTime();
  refreshProgress();
  updateSystemPosition();
}

function showSpeed() {
  const speed = player.state.speed;
  $("speed").textContent = `${speed}×`;
  $("speed").setAttribute("aria-label", `Playback speed ${speed} times. Change speed`);
}

function showPlaying(playing) {
  $("play").textContent = playing ? "Pause" : "Play";
  $("play").setAttribute("aria-label", playing ? "Pause" : "Play");
  if ("mediaSession" in navigator) navigator.mediaSession.playbackState = playing ? "playing" : "paused";
}

/** Shows elapsed and remaining time, for the given position or the player's own. */
function showTime(seconds = player.position()) {
  const total = player.duration();
  $("elapsed").textContent = formatTime(seconds);
  $("remaining").textContent = `−${formatTime(Math.max(0, total - seconds))}`;
  if (!dragging) $("seek").value = Math.floor(seconds);
}

async function openTranscript() {
  if (!player.current) return;
  const shown = player.current;
  $("transcript-title").textContent = `${shown.number}. ${shown.title}`;
  $("transcript-body").textContent = "Loading…";
  $("library").hidden = true;
  $("transcript").hidden = false;
  window.scrollTo(0, 0);
  // Move keyboard and screen-reader focus into the transcript, unless playback changed episode while it was open.
  if (!$("transcript").contains(document.activeElement)) $("close-transcript").focus({ preventScroll: true });
  try {
    const response = await fetch(shown.transcript);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const html = await response.text();
    // The fragment is generated by our own build from escaped text, so it is safe to insert as markup.
    if (player.current === shown) $("transcript-body").innerHTML = html;
  } catch (error) {
    if (player.current === shown) {
      $("transcript-body").textContent = `The transcript could not be loaded (${error.message}).`;
    }
  }
}

function closeTranscript() {
  $("transcript").hidden = true;
  $("library").hidden = false;
  const row = document.querySelector('.episode[aria-current="true"]');
  if (row) {
    row.scrollIntoView({ block: "center" });
    row.focus({ preventScroll: true }); // the button that had focus is now hidden
  }
}

/** Gives the lock screen and headphone buttons the episode's details and controls. */
function describeToSystem(episode) {
  if (!("mediaSession" in navigator)) return;
  const part = course.parts.find((p) => p.number === episode.part);
  navigator.mediaSession.metadata = new MediaMetadata({
    title: `${episode.number}. ${episode.title}`,
    artist: course.title,
    album: part ? `Part ${part.number}: ${part.title}` : course.title,
    artwork: [{ src: "cover.png", sizes: "1400x1400", type: "image/png" }],
  });
  const actions = {
    play: () => player.play(),
    pause: () => audio.pause(),
    seekbackward: (details) => seekBy(-(details.seekOffset || BACK_SECONDS)),
    seekforward: (details) => seekBy(details.seekOffset || FORWARD_SECONDS),
    seekto: (details) => {
      player.seekTo(details.seekTime);
      afterSeek();
    },
    previoustrack: () => {
      player.skipToPrevious();
      showEpisode();
    },
    nexttrack: () => {
      player.skipToNext();
      showEpisode();
    },
  };
  for (const [action, handler] of Object.entries(actions)) {
    try {
      navigator.mediaSession.setActionHandler(action, handler);
    } catch {
      // A browser that does not support an action throws; the others still work.
    }
  }
}

function updateSystemPosition() {
  if (!("mediaSession" in navigator) || !navigator.mediaSession.setPositionState) return;
  const duration = player.duration();
  if (!(duration > 0)) return;
  try {
    navigator.mediaSession.setPositionState({
      duration,
      playbackRate: audio.playbackRate || 1,
      position: Math.min(Math.max(0, player.position()), duration),
    });
  } catch {
    // Rejected for values the browser considers inconsistent; the next update corrects it.
  }
}
