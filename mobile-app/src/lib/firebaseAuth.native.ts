/**
 * Firebase Auth for Android / iOS. Sessions are kept in AsyncStorage so the
 * user stays signed in after closing the app.
 */
// getReactNativePersistence is imported from '@firebase/auth' because the
// 'firebase/auth' wrapper (v12) re-exports it at runtime but does not include
// it in its TypeScript types. Both names point to the same module.
import { getReactNativePersistence } from '@firebase/auth';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { getApp, getApps, initializeApp } from 'firebase/app';
import { type Auth, getAuth, initializeAuth } from 'firebase/auth';

import { config } from './config';

let auth: Auth | null = null;

export function getFirebaseAuth(): Auth {
  if (auth) return auth;
  const app = getApps().length ? getApp() : initializeApp(config.firebase);
  try {
    auth = initializeAuth(app, { persistence: getReactNativePersistence(AsyncStorage) });
  } catch {
    // initializeAuth throws if it already ran (fast refresh during development)
    auth = getAuth(app);
  }
  return auth;
}
