/**
 * App configuration. Values come from mobile-app/.env (see .env.example).
 * Only variables starting with EXPO_PUBLIC_ are visible to the app.
 */

export const config = {
  /** Backend API base URL, e.g. http://192.168.0.105:8000 or https://your-api.onrender.com */
  apiUrl: (process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000').replace(/\/+$/, ''),

  /** "firebase" for real accounts, "dev" to test without Firebase (backend must also use AUTH_MODE=dev) */
  authMode: (process.env.EXPO_PUBLIC_AUTH_MODE ?? 'dev') as 'firebase' | 'dev',

  firebase: {
    apiKey: process.env.EXPO_PUBLIC_FIREBASE_API_KEY ?? '',
    authDomain: process.env.EXPO_PUBLIC_FIREBASE_AUTH_DOMAIN ?? '',
    projectId: process.env.EXPO_PUBLIC_FIREBASE_PROJECT_ID ?? '',
    appId: process.env.EXPO_PUBLIC_FIREBASE_APP_ID ?? '',
  },

  /** Must match CONSENT_VERSION on the backend. Bump it when the consent text changes. */
  consentVersion: '1.0',

  /** Photos are resized on the phone before upload (faster on mobile data). */
  uploadMaxSide: 1024,

  appName: 'SkinScreen',
  project: {
    course: 'EEE400 Capstone Project',
    university: 'Department of EEE, East West University',
    supervisor: 'Dr. Anisul Haque',
    team: [
      'Madina Khanom Vabna',
      'Palash Das',
      'Hossain Mohammed Siuam',
      'Md. Mostafizur Rahman Tuhab',
    ],
  },
};
