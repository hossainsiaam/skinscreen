// Type entry point only. At runtime the bundler picks firebaseAuth.native.ts
// (Android / iOS) or firebaseAuth.web.ts (browser) automatically.
export { getFirebaseAuth } from './firebaseAuth.native';
