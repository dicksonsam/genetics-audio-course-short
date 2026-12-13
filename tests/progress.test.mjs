// Stored listening state and the decisions made from it (web/progress.js).

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  STORAGE_KEY,
  SPEEDS,
  courseProgress,
  emptyState,
  formatLength,
  formatTime,
  isFinished,
  loadState,
  nextEpisode,
  nextSpeed,
  previousEpisode,
  resumeTarget,
  saveState,
  startPosition,
} from "../web/progress.js";

/** A localStorage stand-in holding raw strings. */
function storageWith(raw) {
  const items = new Map(raw === undefined ? [] : [[STORAGE_KEY, raw]]);
  return {
    getItem: (key) => (items.has(key) ? items.get(key) : null),
    setItem: (key, value) => items.set(key, String(value)),
    items,
  };
}

const EPISODES = [
  { number: 1, seconds: 600 },
  { number: 2, seconds: 900 },
  { number: 3, seconds: 1200 },
];

function state(overrides = {}) {
  return { ...emptyState(), ...overrides };
}

describe("loadState", () => {
  test("a first visit gives the empty state", () => {
    assert.deepEqual(loadState(storageWith(undefined)), emptyState());
  });

  test("reads back what saveState wrote", () => {
    const storage = storageWith(undefined);
    const saved = { current: 2, speed: 1.4, positions: { 1: 12.5, 2: 0 }, finished: { 1: true } };

    saveState(storage, saved);

    assert.deepEqual(loadState(storage), saved);
  });

  for (const raw of ["{not json", "", "undefined", "[", "\u0000"]) {
    test(`malformed JSON ${JSON.stringify(raw)} gives the empty state`, () => {
      assert.deepEqual(loadState(storageWith(raw)), emptyState());
    });
  }

  for (const raw of ["null", "42", '"text"', "true"]) {
    test(`a stored ${raw} gives the empty state`, () => {
      assert.deepEqual(loadState(storageWith(raw)), emptyState());
    });
  }

  test("a storage whose getItem throws gives the empty state", () => {
    const storage = {
      getItem() {
        throw new Error("SecurityError");
      },
    };

    assert.deepEqual(loadState(storage), emptyState());
  });

  test("drops values of the wrong type and keeps the good ones", () => {
    const raw = JSON.stringify({
      current: "3",
      speed: 1.5,
      positions: { 1: 30, 2: "40", 3: -5, 4: null, 5: [], 6: 0 },
      finished: { 1: true, 2: "yes", 3: 1, 4: false },
    });

    assert.deepEqual(loadState(storageWith(raw)), {
      current: null,
      speed: 1,
      positions: { 1: 30, 6: 0 },
      finished: { 1: true },
    });
  });

  test("a non-integer current episode is dropped", () => {
    assert.equal(loadState(storageWith(JSON.stringify({ current: 2.5 }))).current, null);
  });

  test("positions or finished of the wrong shape are ignored", () => {
    for (const bad of [null, 5, "abc", true]) {
      const loaded = loadState(storageWith(JSON.stringify({ current: 1, positions: bad, finished: bad })));

      assert.deepEqual(loaded.positions, {}, `positions ${JSON.stringify(bad)}`);
      assert.deepEqual(loaded.finished, {}, `finished ${JSON.stringify(bad)}`);
      assert.equal(loaded.current, 1);
    }
  });

  test(
    "positions stored as an array are ignored",
    () => {
      assert.deepEqual(loadState(storageWith(JSON.stringify({ positions: [1, 2] }))).positions, {});
    },
  );

  test("an array at the top level gives the empty state", () => {
    assert.deepEqual(loadState(storageWith("[1, 2]")), emptyState());
  });

  test("every listed speed is accepted", () => {
    for (const speed of SPEEDS) {
      assert.equal(loadState(storageWith(JSON.stringify({ speed }))).speed, speed);
    }
  });
});

describe("saveState", () => {
  test("a storage whose setItem throws is ignored", () => {
    const storage = {
      setItem() {
        throw new Error("QuotaExceededError");
      },
    };

    assert.doesNotThrow(() => saveState(storage, emptyState()));
  });

  test("writes under the versioned key", () => {
    const storage = storageWith(undefined);

    saveState(storage, state({ current: 2 }));

    assert.equal(JSON.parse(storage.items.get(STORAGE_KEY)).current, 2);
  });

  test("does not touch the full course's progress, which shares this origin's storage", () => {
    const fullCourse = JSON.stringify({ current: 17, episodes: { 17: { position: 300 } } });
    const storage = storageWith(undefined);
    storage.items.set("genetics-by-ear:v1", fullCourse);

    saveState(storage, state({ current: 2 }));

    assert.equal(storage.items.get("genetics-by-ear:v1"), fullCourse);
    assert.equal(loadState(storage).current, 2);
  });
});

describe("isFinished", () => {
  test("near the end counts as finished, well before it does not", () => {
    assert.equal(isFinished(595, 600), true);
    assert.equal(isFinished(600, 600), true);
    assert.equal(isFinished(500, 600), false);
  });

  test("an unknown or zero duration is never finished", () => {
    assert.equal(isFinished(10, NaN), false);
    assert.equal(isFinished(10, 0), false);
    assert.equal(isFinished(10, Infinity), false);
  });
});

describe("nextEpisode and previousEpisode", () => {
  test("move through the course and stop at either end", () => {
    assert.equal(nextEpisode(EPISODES, 1), EPISODES[1]);
    assert.equal(nextEpisode(EPISODES, 3), null);
    assert.equal(previousEpisode(EPISODES, 2), EPISODES[0]);
    assert.equal(previousEpisode(EPISODES, 1), null);
  });

  test("an unknown episode has no neighbours", () => {
    assert.equal(nextEpisode(EPISODES, 99), null);
    assert.equal(previousEpisode(EPISODES, 99), null);
  });
});

describe("resumeTarget", () => {
  test("an empty course has nothing to resume", () => {
    assert.equal(resumeTarget([], emptyState()), null);
  });

  test("a first visit starts at the first episode", () => {
    assert.equal(resumeTarget(EPISODES, emptyState()), EPISODES[0]);
  });

  test("the episode last played is resumed if unfinished", () => {
    assert.equal(resumeTarget(EPISODES, state({ current: 2, positions: { 2: 100 } })), EPISODES[1]);
  });

  test("if the last played episode is finished, the first unfinished one is chosen", () => {
    const s = state({ current: 2, finished: { 1: true, 2: true } });

    assert.equal(resumeTarget(EPISODES, s), EPISODES[2]);
  });

  test("an earlier unfinished episode wins over later ones", () => {
    const s = state({ current: 3, finished: { 2: true, 3: true } });

    assert.equal(resumeTarget(EPISODES, s), EPISODES[0]);
  });

  test("when everything is finished, the course starts again", () => {
    const s = state({ current: 3, finished: { 1: true, 2: true, 3: true } });

    assert.equal(resumeTarget(EPISODES, s), EPISODES[0]);
  });

  test("a stored episode that no longer exists falls back to the first unfinished one", () => {
    const s = state({ current: 42, finished: { 1: true } });

    assert.equal(resumeTarget(EPISODES, s), EPISODES[1]);
  });
});

describe("startPosition", () => {
  test("an unheard episode starts at zero", () => {
    assert.equal(startPosition(EPISODES[0], emptyState()), 0);
  });

  test("a part-heard episode starts at its saved position", () => {
    assert.equal(startPosition(EPISODES[0], state({ positions: { 1: 123.4 } })), 123.4);
  });

  test("a finished episode starts again from zero", () => {
    assert.equal(startPosition(EPISODES[0], state({ positions: { 1: 123 }, finished: { 1: true } })), 0);
  });

  test("a saved position at the very end starts from zero", () => {
    assert.equal(startPosition(EPISODES[0], state({ positions: { 1: 595 } })), 0);
  });
});

describe("nextSpeed", () => {
  test("cycles through every speed and back to the first", () => {
    const seen = [SPEEDS[0]];
    for (let i = 0; i < SPEEDS.length; i += 1) seen.push(nextSpeed(seen.at(-1)));

    assert.deepEqual(seen.slice(0, -1), SPEEDS);
    assert.equal(seen.at(-1), SPEEDS[0]);
  });

  test("an unknown speed goes to the first in the cycle", () => {
    assert.equal(nextSpeed(3.7), SPEEDS[0]);
  });
});

describe("courseProgress", () => {
  test("counts finished episodes and the time left, from saved positions", () => {
    const s = state({ finished: { 1: true }, positions: { 1: 0, 2: 300 } });

    assert.deepEqual(courseProgress(EPISODES, s), { finished: 1, total: 3, remainingSeconds: 600 + 1200 });
  });

  test("a position past the end counts as no time left, not negative time", () => {
    const s = state({ positions: { 1: 9999 } });

    assert.equal(courseProgress(EPISODES, s).remainingSeconds, 900 + 1200);
  });

  test("an empty course has no progress", () => {
    assert.deepEqual(courseProgress([], emptyState()), { finished: 0, total: 0, remainingSeconds: 0 });
  });
});

describe("formatTime", () => {
  const cases = [
    [0, "0:00"],
    [5, "0:05"],
    [59.99, "0:59"],
    [60, "1:00"],
    [3599, "59:59"],
    [3600, "1:00:00"],
    [3661, "1:01:01"],
    [36000, "10:00:00"],
    [-5, "0:00"],
    [NaN, "0:00"],
    [Infinity, "0:00"],
    [undefined, "0:00"],
  ];
  for (const [seconds, expected] of cases) {
    test(`${seconds} -> ${expected}`, () => {
      assert.equal(formatTime(seconds), expected);
    });
  }
});

describe("formatLength", () => {
  const cases = [
    [0, "0 min"],
    [29, "0 min"],
    [30, "1 min"],
    [840, "14 min"],
    [3569, "59 min"],
    [3570, "1 h"], // rounds up to 60 minutes, shown as an hour rather than "60 min"
    [3600, "1 h"],
    [5 * 3600 + 20 * 60, "5 h 20 min"],
    [7200 + 59, "2 h 1 min"],
  ];
  for (const [seconds, expected] of cases) {
    test(`${seconds} -> ${expected}`, () => {
      assert.equal(formatLength(seconds), expected);
    });
  }
});
