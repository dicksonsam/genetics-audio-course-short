// Playback rules (web/player.js), driven through a fake media element and the same event-to-method mapping
// that web/app.js uses.

import assert from "node:assert/strict";
import { afterEach, beforeEach, describe, test } from "node:test";

import { MAX_RESUME_ATTEMPTS, Player } from "../web/player.js";
import { STORAGE_KEY, SPEEDS } from "../web/progress.js";

/**
 * Stands in for an <audio> element. Seeks are ignored while `seekable` is false, as Safari on iOS does before the
 * audio can be seeked; `throwOnIgnoredSeek` makes an ignored seek throw instead, as some browsers do.
 */
class FakeMedia {
  constructor({ seekable = true, throwOnIgnoredSeek = false } = {}) {
    this.seekable = seekable;
    this.throwOnIgnoredSeek = throwOnIgnoredSeek;
    this.src = "";
    this.readyState = 0;
    this.duration = NaN;
    this.time = 0;
    this.paused = true;
    this.playCalls = 0;
    this.playResult = undefined;
    this.playbackRate = 1;
    this.defaultPlaybackRate = 1;
  }

  get currentTime() {
    return this.time;
  }

  set currentTime(value) {
    if (this.seekable) this.time = value;
    else if (this.throwOnIgnoredSeek) throw new Error("InvalidStateError");
  }

  load() {
    this.readyState = 0;
    this.duration = NaN;
    this.time = 0;
    this.playbackRate = this.defaultPlaybackRate;
  }

  play() {
    this.playCalls += 1;
    this.paused = false;
    return this.playResult === undefined ? Promise.resolve() : this.playResult();
  }

  pause() {
    this.paused = true;
  }

  // Test controls: what the browser does on its own.
  metadataLoaded(duration) {
    this.readyState = 1;
    this.duration = duration;
  }

  playsTo(seconds) {
    this.time = seconds;
  }
}

/** A localStorage stand-in. */
function memoryStorage(initial) {
  const items = new Map(initial ? [[STORAGE_KEY, JSON.stringify(initial)]] : []);
  return {
    getItem: (key) => (items.has(key) ? items.get(key) : null),
    setItem: (key, value) => items.set(key, String(value)),
    stored: () => JSON.parse(items.get(STORAGE_KEY)),
  };
}

const EPISODES = [
  { number: 1, audio: "audio/01-dna.m4a?v=aaaa", seconds: 600 },
  { number: 2, audio: "audio/02-genes.m4a?v=bbbb", seconds: 900 },
  { number: 3, audio: "audio/03-alleles.m4a?v=cccc", seconds: 1200 },
];

/** Forwards a media event to the player the way app.js does. */
function fire(player, event) {
  switch (event) {
    case "loadedmetadata":
    case "canplay":
    case "seeked":
      return player.applyPendingStart();
    case "play":
      return player.onPlay();
    case "playing":
      player.applyPendingStart();
      return player.applySpeed();
    case "pause":
    case "visibilitychange":
      return player.remember();
    case "timeupdate":
      return player.onTimeUpdate();
    case "ended":
      return player.onEnded();
    default:
      throw new Error(`unknown event ${event}`);
  }
}

function setup({ saved, media = new FakeMedia() } = {}) {
  const storage = memoryStorage(saved);
  const player = new Player({ media, storage, episodes: EPISODES });
  return { player, media, storage };
}

/** A player playing episode 1 from `at` seconds, with metadata loaded and nothing pending. */
function playingAt(at, saved) {
  const env = setup({ saved });
  env.player.select(EPISODES[0], { play: true });
  env.media.metadataLoaded(600);
  fire(env.player, "loadedmetadata");
  env.media.playsTo(at);
  return env;
}

describe("resuming a saved position", () => {
  const saved = { current: 1, positions: { 1: 120 } };

  test("the source asks the browser to start at the saved position", () => {
    const { player, media } = setup({ saved });

    assert.equal(player.openAtResumePoint(), EPISODES[0]);

    assert.equal(media.src, "audio/01-dna.m4a?v=aaaa#t=120");
    assert.equal(media.playCalls, 0);
    assert.equal(player.position(), 120);
  });

  test("an episode with no saved position loads without a start fragment", () => {
    const { player, media } = setup();

    player.openAtResumePoint();

    assert.equal(media.src, "audio/01-dna.m4a?v=aaaa");
  });

  test("a seek the browser ignores does not let saving overwrite the position with zero", () => {
    const { player, media, storage } = setup({ saved, media: new FakeMedia({ seekable: false }) });
    player.openAtResumePoint();

    media.metadataLoaded(600);
    for (const event of ["loadedmetadata", "canplay", "play", "playing", "pause", "visibilitychange"]) {
      fire(player, event);
    }
    for (const t of [0.25, 0.5, 6, 11]) {
      media.playsTo(t); // playback runs from the start because the seek did not land
      fire(player, "timeupdate");
    }

    assert.equal(storage.stored().positions[1], 120);
    assert.equal(player.position(), 120);
  });

  test("switching episodes while the resume is pending keeps the saved position", () => {
    const { player, media, storage } = setup({ saved, media: new FakeMedia({ seekable: false }) });
    player.openAtResumePoint();
    media.metadataLoaded(600);
    fire(player, "loadedmetadata");

    player.select(EPISODES[1], { play: true });

    assert.equal(storage.stored().positions[1], 120);
    assert.equal(storage.stored().current, 2);
  });

  test("once the seek lands the position is confirmed and saving resumes", () => {
    const { player, media, storage } = setup({ saved, media: new FakeMedia({ seekable: false }) });
    player.openAtResumePoint();
    media.metadataLoaded(600);
    fire(player, "loadedmetadata");
    fire(player, "timeupdate");

    media.seekable = true;
    fire(player, "canplay"); // the retry lands
    assert.equal(media.currentTime, 120);
    fire(player, "seeked");

    media.playsTo(122);
    assert.equal(player.position(), 122); // follows the media again, no longer the pending target
    media.playsTo(126);
    fire(player, "timeupdate");
    assert.equal(storage.stored().positions[1], 126);
  });

  test("a browser that honours the start fragment needs no seek", () => {
    const { player, media, storage } = setup({ saved });
    player.openAtResumePoint();

    media.metadataLoaded(600);
    media.playsTo(120); // the browser started at #t=120 itself
    fire(player, "loadedmetadata");
    media.playsTo(125.5);
    fire(player, "timeupdate");

    assert.equal(storage.stored().positions[1], 125.5);
  });

  test("a seek that throws is retried on a later event", () => {
    const media = new FakeMedia({ seekable: false, throwOnIgnoredSeek: true });
    const { player, storage } = setup({ saved, media });
    player.openAtResumePoint();
    media.metadataLoaded(600);

    assert.doesNotThrow(() => fire(player, "loadedmetadata"));
    fire(player, "pause");
    assert.equal(storage.stored().positions[1], 120);

    media.seekable = true;
    fire(player, "timeupdate");
    assert.equal(media.currentTime, 120);
  });

  test("nothing is attempted before metadata, so early events do not use up attempts", () => {
    const { player, media, storage } = setup({ saved, media: new FakeMedia({ seekable: false }) });
    player.openAtResumePoint();

    for (let i = 0; i < MAX_RESUME_ATTEMPTS * 2; i += 1) fire(player, "timeupdate"); // readyState is still 0
    media.metadataLoaded(600);
    media.seekable = true;
    fire(player, "loadedmetadata");

    assert.equal(media.currentTime, 120);
    assert.equal(storage.stored().positions[1], 120);
  });

  test("after the maximum number of failed attempts it gives up so playback still saves", () => {
    const { player, media, storage } = setup({ saved, media: new FakeMedia({ seekable: false }) });
    player.openAtResumePoint();
    media.metadataLoaded(600);

    fire(player, "loadedmetadata"); // attempt 1
    for (let attempt = 2; attempt <= MAX_RESUME_ATTEMPTS; attempt += 1) {
      media.playsTo(attempt * 0.25);
      fire(player, "timeupdate");
    }
    assert.equal(storage.stored().positions[1], 120, "still waiting after the last allowed attempt");

    media.playsTo(7);
    fire(player, "timeupdate");

    assert.equal(storage.stored().positions[1], 7);
    assert.equal(player.position(), 7);
  });

  test("a saved position beyond the real duration resumes just before the end", () => {
    const { player, media } = setup({ saved: { current: 1, positions: { 1: 500 } } });
    player.openAtResumePoint();

    media.metadataLoaded(300); // shorter than the index said, e.g. re-rendered
    fire(player, "loadedmetadata");

    assert.equal(media.currentTime, 299);
  });
});

describe("seeking", () => {
  test("seekTo before metadata is held and applied once metadata arrives", () => {
    const { player, media, storage } = setup();
    player.select(EPISODES[0], { play: false });

    player.seekTo(300);

    assert.equal(media.currentTime, 0);
    assert.equal(player.position(), 300);
    assert.equal(storage.stored().positions[1], 300);

    media.metadataLoaded(600);
    fire(player, "loadedmetadata");
    assert.equal(media.currentTime, 300);
  });

  test("seekTo before metadata clamps to the indexed length", () => {
    const { player } = setup();
    player.select(EPISODES[0], { play: false });

    player.seekTo(10_000);

    assert.equal(player.position(), 599);
  });

  test("seekBy cannot go before the start", () => {
    const { player, media, storage } = playingAt(5);

    player.seekBy(-15);

    assert.equal(media.currentTime, 0);
    assert.equal(storage.stored().positions[1], 0);
  });

  test("seekBy cannot go past one second before the end", () => {
    const { player, media } = playingAt(590);

    player.seekBy(30);

    assert.equal(media.currentTime, 599);
  });

  test("repeated skips before the first seek completes add up", () => {
    const { player, media } = playingAt(100);

    player.seekBy(30);
    player.seekBy(30);

    assert.equal(player.position(), 160);
    assert.equal(media.currentTime, 160);
  });

  test("a non-finite target or no loaded episode is ignored", () => {
    const { player, media } = playingAt(100);
    player.seekTo(NaN);
    assert.equal(media.currentTime, 100);

    const fresh = setup();
    assert.doesNotThrow(() => fresh.player.seekTo(10));
    assert.doesNotThrow(() => fresh.player.seekBy(10));
  });

  test(
    "a short seek of a second or two moves the media",
    () => {
      const { player, media } = playingAt(100);

      player.seekTo(102);

      assert.equal(media.currentTime, 102);
    },
  );
});

describe("saving progress", () => {
  test("position is saved every few seconds of playback, not on every update", () => {
    const { player, media, storage } = playingAt(0);
    fire(player, "seeked");

    media.playsTo(1);
    fire(player, "timeupdate");
    assert.equal(storage.stored().positions[1] ?? 0, 0);

    media.playsTo(6);
    fire(player, "timeupdate");
    assert.equal(storage.stored().positions[1], 6);
  });

  test("leaving an episode saves where it was", () => {
    const { player, media, storage } = playingAt(200);

    player.skipToNext();

    assert.equal(storage.stored().positions[1], 200);
    assert.equal(storage.stored().current, 2);
    assert.equal(media.src, EPISODES[1].audio);
  });

  test("remember marks an episode finished near its end", () => {
    const { player, media, storage } = playingAt(590);

    fire(player, "pause");

    assert.equal(storage.stored().finished[1], true);
    assert.equal(storage.stored().positions[1], 590);
    void media;
  });

  test("remember does not mark an episode finished well before its end", () => {
    const { player, storage } = playingAt(400);

    fire(player, "pause");

    assert.equal(storage.stored().finished[1], undefined);
  });

  test("remember before metadata saves nothing", () => {
    const { player, storage } = setup({ saved: { current: 1, positions: { 1: 0 } } });
    player.select(EPISODES[1], { play: false });
    player.media.playsTo(0);

    fire(player, "pause");

    assert.equal(storage.stored().positions[2], undefined);
  });
});

describe("the end of an episode", () => {
  test("marks it finished, resets its position and plays the next one", () => {
    const { player, media, storage } = playingAt(600, { current: 1, positions: { 2: 45 } });
    const playsBefore = media.playCalls;
    fire(player, "pause"); // browsers fire pause just before ended

    const next = fire(player, "ended");

    assert.equal(next, EPISODES[1]);
    const stored = storage.stored();
    assert.equal(stored.finished[1], true);
    assert.equal(stored.positions[1], 0);
    assert.equal(stored.current, 2);
    assert.equal(player.current, EPISODES[1]);
    assert.equal(media.src, "audio/02-genes.m4a?v=bbbb#t=45"); // the next episode resumes where it was left
    assert.equal(media.playCalls, playsBefore + 1);
  });

  test("at the last episode it stays put and does not play", () => {
    const { player, media, storage } = setup();
    player.select(EPISODES[2], { play: true });
    media.metadataLoaded(1200);
    fire(player, "loadedmetadata");
    media.playsTo(1200);
    const playsBefore = media.playCalls;
    const srcBefore = media.src;

    const next = fire(player, "ended");

    assert.equal(next, null);
    assert.equal(player.current, EPISODES[2]);
    assert.equal(media.src, srcBefore);
    assert.equal(media.playCalls, playsBefore);
    assert.equal(storage.stored().finished[3], true);
    assert.equal(storage.stored().positions[3], 0);
  });

  test("ended with nothing loaded does nothing", () => {
    const { player } = setup();

    assert.equal(fire(player, "ended"), null);
  });

  test("playing a finished episode again clears its tick and starts from the beginning", () => {
    const { player, media, storage } = setup({ saved: { current: 2, positions: { 1: 0 }, finished: { 1: true } } });

    player.select(EPISODES[0], { play: true });
    assert.equal(media.src, EPISODES[0].audio);
    media.metadataLoaded(600);
    fire(player, "play");

    assert.equal(storage.stored().finished[1], undefined);
    assert.equal(storage.stored().positions[1], 0);
  });

  test("playing an unfinished episode leaves other finished ticks alone", () => {
    const { player, storage } = setup({ saved: { finished: { 1: true } } });

    player.select(EPISODES[1], { play: true });
    fire(player, "play");

    assert.equal(storage.stored().finished[1], true);
  });
});

describe("speed", () => {
  test("cycleSpeed sets both rates and persists", () => {
    const { player, media, storage } = playingAt(10);

    const speed = player.cycleSpeed();

    assert.equal(speed, SPEEDS[1]);
    assert.equal(media.playbackRate, SPEEDS[1]);
    assert.equal(media.defaultPlaybackRate, SPEEDS[1]);
    assert.equal(storage.stored().speed, SPEEDS[1]);
  });

  test("the saved speed is applied when the next session loads an episode", () => {
    const media = new FakeMedia();
    const { player } = setup({ saved: { speed: 1.6 }, media });

    player.openAtResumePoint();

    assert.equal(media.playbackRate, 1.6);
    assert.equal(media.defaultPlaybackRate, 1.6);
  });

  test("the speed survives loading the next episode", () => {
    const { player, media } = playingAt(10);
    player.cycleSpeed();

    player.skipToNext();

    assert.equal(media.playbackRate, SPEEDS[1]);
  });
});

describe("play", () => {
  let rejections;
  const onRejection = (reason) => rejections.push(reason);
  beforeEach(() => {
    rejections = [];
    process.on("unhandledRejection", onRejection);
  });
  afterEach(() => {
    process.off("unhandledRejection", onRejection);
  });

  test("a refused play() does not throw or leave an unhandled rejection", async () => {
    const media = new FakeMedia();
    media.playResult = () => Promise.reject(new Error("NotAllowedError"));
    const { player } = setup({ media });

    assert.doesNotThrow(() => player.select(EPISODES[0], { play: true }));
    await new Promise((resolve) => setTimeout(resolve, 10));

    assert.equal(media.playCalls, 1);
    assert.deepEqual(rejections, []);
    assert.equal(player.current, EPISODES[0]); // the episode stays loaded
  });

  test("a play() that returns nothing, as older browsers do, is fine", () => {
    const media = new FakeMedia();
    media.playResult = () => undefined;
    const { player } = setup({ media });

    assert.doesNotThrow(() => player.select(EPISODES[0], { play: true }));
  });

  test("play and togglePlay with nothing loaded do nothing", () => {
    const { player, media } = setup();

    player.play();
    player.togglePlay();

    assert.equal(media.playCalls, 0);
  });

  test("togglePlay pauses a playing episode and resumes a paused one", () => {
    const { player, media } = playingAt(10);
    assert.equal(media.paused, false);

    player.togglePlay();
    assert.equal(media.paused, true);

    player.togglePlay();
    assert.equal(media.paused, false);
  });
});

describe("opening the page", () => {
  test("an empty course opens nothing", () => {
    const storage = memoryStorage();
    const media = new FakeMedia();
    const player = new Player({ media, storage, episodes: [] });

    assert.equal(player.openAtResumePoint(), null);
    assert.equal(media.src, "");
  });

  test("skipping back from the first episode and forward from the last does nothing", () => {
    const { player, media } = setup();
    player.select(EPISODES[0], { play: false });
    player.skipToPrevious();
    assert.equal(player.current, EPISODES[0]);

    player.select(EPISODES[2], { play: false });
    const src = media.src;
    player.skipToNext();
    assert.equal(media.src, src);
  });
});

describe("recovering from a failed load", () => {
  test("Play after a load failure loads the episode again and plays it", () => {
    const { player, media } = setup();
    player.select(EPISODES[1], { play: true });
    const playsBefore = media.playCalls;
    media.src = "";

    player.onError();
    player.togglePlay();

    assert.equal(media.src, EPISODES[1].audio);
    assert.equal(media.playCalls, playsBefore + 1);
    assert.equal(player.current, EPISODES[1]);
  });

  test("a retry resumes from the position reached before the connection dropped", () => {
    const { player, media, storage } = setup();
    player.select(EPISODES[1], { play: true });
    media.metadataLoaded(900);
    media.playsTo(300);
    fire(player, "pause");

    media.playsTo(0); // a failed element reports zero
    player.onError();
    fire(player, "pause"); // must not save that zero
    player.play();
    media.metadataLoaded(900);
    fire(player, "loadedmetadata");

    assert.equal(storage.stored().positions[2], 300);
    assert.equal(media.currentTime, 300);
  });

  test("choosing another episode after a failure plays it normally", () => {
    const { player, media } = setup();
    player.select(EPISODES[0], { play: true });
    player.onError();

    player.select(EPISODES[2], { play: true });
    const playsBefore = media.playCalls;
    media.pause();
    player.togglePlay();

    assert.equal(media.src, EPISODES[2].audio);
    assert.equal(media.playCalls, playsBefore + 1); // a plain play, not another reload
  });
});
