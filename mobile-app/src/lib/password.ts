/**
 * Password rules, the same as the backend (backend-api/app/passwords.py).
 * The app checks them while the user types; the server checks them again,
 * so a modified app cannot set an easy password.
 */

const COMMON = new Set([
  'password1', 'password12', 'password123', 'passw0rd', 'p@ssw0rd', 'p@ssword1',
  'abc12345', 'abcd1234', 'abc123456', 'a1234567', 'a12345678', '1234abcd', '12345abc',
  'qwerty12', 'qwerty123', 'qwerty1234', '1q2w3e4r', '1q2w3e4r5t', 'q1w2e3r4', 'a1b2c3d4',
  'zaq12wsx', '1qaz2wsx', 'iloveyou1', 'welcome1', 'welcome123', 'admin123', 'admin1234',
  'letmein1', 'monkey123', 'dragon123', 'sunshine1', 'princess1', 'football1', 'baseball1',
  'test1234', 'test12345', 'user1234', 'login123', 'changeme1', 'bangladesh1', 'dhaka1234',
  'skinscreen1', 'skinscreen123',
]);

/** Longest run of one repeated character or of a +1/-1 sequence (1234, dcba) */
function longestRun(pw: string) {
  if (!pw) return 0;
  let best = 1;
  let same = 1;
  let up = 1;
  let down = 1;
  for (let i = 1; i < pw.length; i++) {
    const d = pw.charCodeAt(i) - pw.charCodeAt(i - 1);
    same = d === 0 ? same + 1 : 1;
    up = d === 1 ? up + 1 : 1;
    down = d === -1 ? down + 1 : 1;
    best = Math.max(best, same, up, down);
  }
  return best;
}

/** What is wrong with the password, or null when it is fine */
export function passwordProblem(pw: string, email?: string | null): string | null {
  if (pw.length < 8) return 'Use at least 8 characters.';
  if (pw.length > 128) return 'Use at most 128 characters.';
  const hasLetter = [...pw].some((c) => c.toLowerCase() !== c.toUpperCase());
  const hasDigit = /[0-9০-৯]/.test(pw); // also Bangla digits, like the server
  if (!hasLetter || !hasDigit) return 'Use both letters and numbers.';
  const low = pw.toLowerCase();
  if (COMMON.has(low)) return 'This password is too common. Please choose another one.';
  if (new Set(low).size < 5) return 'Use more different characters. Repeating a few characters is easy to guess.';
  if (longestRun(low) >= low.length - 2) return 'Avoid simple runs like 12345678 or abcdefg.';
  const name = (email ?? '').split('@')[0].toLowerCase();
  if (name.length >= 4 && low.includes(name)) return 'Do not use your email name in the password.';
  return null;
}

export const PASSWORD_RULES = 'At least 8 characters, with letters and numbers. Avoid easy ones like 12345678.';
