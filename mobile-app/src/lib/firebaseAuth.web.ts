/**
 * Firebase Auth for the web build (used for testing in a browser).
 * getAuth() on the web already keeps the user signed in (IndexedDB persistence).
 */
import { getApp, getApps, initializeApp } from 'firebase/app';
import { type Auth, getAuth } from 'firebase/auth';

import { config } from './config';

let auth: Auth | null = null;

export function getFirebaseAuth(): Auth {
  if (auth) return auth;
  const app = getApps().length ? getApp() : initializeApp(config.firebase);
  auth = getAuth(app);
  return auth;
}
