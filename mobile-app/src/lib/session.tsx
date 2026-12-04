/**
 * Session state for the whole app:
 *   consent  saved on the phone first (the consent screen comes before login,
 *            as in Figure 2.3.2), then copied to the backend after sign in
 *   user     Firebase Auth user, or a dev user in AUTH_MODE=dev.
 *            New accounts are created by the BACKEND only after the user types the
 *            6 digit code we emailed (see backend email_codes.py), so they are
 *            verified from the start. Older unverified accounts see the
 *            "verify email" screen and confirm with a code too.
 *
 * The root layout uses these values to decide which screens are reachable.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import {
  onAuthStateChanged,
  reload,
  signInWithEmailAndPassword,
  signOut as fbSignOut,
} from 'firebase/auth';
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from 'react';

import { api, setTokenGetter } from './api';
import { config } from './config';
import { getFirebaseAuth } from './firebaseAuth';
import { passwordProblem } from './password';
import type { Consent } from './types';

const CONSENT_KEY = 'skinscreen.consent.v1';
const DEV_USER_KEY = 'skinscreen.devUser.v1';

export type SessionUser = { uid: string; email: string | null; emailVerified: boolean };

type SessionValue = {
  isLoading: boolean;
  consent: Consent | null;
  user: SessionUser | null;
  acceptConsent: (c: { allowImageStorage: boolean; allowResearchUse: boolean }) => Promise<void>;
  updateConsent: (c: { allowImageStorage: boolean; allowResearchUse: boolean }) => Promise<void>;
  withdrawConsent: () => Promise<void>;
  signIn: (email: string, password: string) => Promise<void>;
  /** Step 1 of sign up, reset or verify: email a 6 digit code */
  sendCode: (email: string, purpose: 'signup' | 'reset' | 'verify') => Promise<{ resendIn: number }>;
  /** Step 2 of sign up: the backend checks the code and creates the account, then we sign in */
  signUp: (email: string, code: string, password: string) => Promise<void>;
  /** Step 2 of "forgot password": new password with the code, then sign in */
  resetPassword: (email: string, code: string, password: string) => Promise<void>;
  /** For older accounts that were never verified */
  verifyWithCode: (code: string) => Promise<void>;
  signOut: () => Promise<void>;
};

const SessionContext = createContext<SessionValue | null>(null);

export function useSession() {
  const v = useContext(SessionContext);
  if (!v) throw new Error('useSession must be used inside <SessionProvider>');
  return v;
}

function friendlyAuthError(e: unknown): Error {
  const code = (e as { code?: string })?.code ?? '';
  const map: Record<string, string> = {
    'auth/invalid-email': 'That email address is not valid.',
    'auth/missing-password': 'Please enter your password.',
    'auth/weak-password': 'Use a password with at least 8 characters.',
    'auth/email-already-in-use': 'An account with this email already exists. Try signing in.',
    'auth/invalid-credential': 'Wrong email or password.',
    'auth/user-not-found': 'No account found with this email.',
    'auth/wrong-password': 'Wrong email or password.',
    'auth/too-many-requests': 'Too many attempts. Please wait a few minutes and try again.',
    'auth/network-request-failed': 'No internet connection.',
  };
  return new Error(map[code] ?? (e as Error)?.message ?? 'Something went wrong. Please try again.');
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [isLoading, setLoading] = useState(true);
  const [consent, setConsent] = useState<Consent | null>(null);
  const [user, setUser] = useState<SessionUser | null>(null);

  // ---- load saved consent + restore the signed-in user -------------------
  useEffect(() => {
    let unsub: (() => void) | undefined;
    (async () => {
      try {
        const raw = await AsyncStorage.getItem(CONSENT_KEY);
        const saved = raw ? (JSON.parse(raw) as Consent) : null;
        // A new consent version means the user must agree again
        setConsent(saved && saved.version === config.consentVersion ? saved : null);
      } catch {
        setConsent(null);
      }

      if (config.authMode === 'dev') {
        const devRaw = await AsyncStorage.getItem(DEV_USER_KEY);
        setUser(devRaw ? { ...(JSON.parse(devRaw) as SessionUser), emailVerified: true } : null);
        setLoading(false);
        return;
      }
      unsub = onAuthStateChanged(getFirebaseAuth(), (fbUser) => {
        setUser(fbUser ? { uid: fbUser.uid, email: fbUser.email, emailVerified: fbUser.emailVerified } : null);
        setLoading(false);
      });
    })();
    return () => unsub?.();
  }, []);

  // ---- token for the API client ------------------------------------------
  // Set while rendering, not in an effect: child screens run their effects first and
  // would otherwise call the API before the token getter exists (after a page reload).
  useMemo(() => {
    setTokenGetter(async () => {
      if (config.authMode === 'dev') return user?.email ? `dev:${user.email}` : null;
      const current = getFirebaseAuth().currentUser;
      return current ? current.getIdToken() : null; // refreshed automatically when it expires
    });
  }, [user]);

  // ---- after sign in, copy the consent to the backend ---------------------
  useEffect(() => {
    if (!user?.emailVerified || !consent?.accepted) return;
    api
      .setConsent({
        accepted: true,
        allow_image_storage: consent.allow_image_storage,
        allow_research_use: consent.allow_research_use ?? false,
        version: consent.version,
      })
      .catch(() => {
        /* retried automatically on the next app start */
      });
  }, [user, consent]);

  const saveConsent = useCallback(async (c: Consent | null) => {
    if (c) await AsyncStorage.setItem(CONSENT_KEY, JSON.stringify(c));
    else await AsyncStorage.removeItem(CONSENT_KEY);
    setConsent(c);
  }, []);

  const acceptConsent = useCallback<SessionValue['acceptConsent']>(
    async ({ allowImageStorage, allowResearchUse }) => {
      await saveConsent({
        accepted: true,
        allow_image_storage: allowImageStorage,
        allow_research_use: allowImageStorage && allowResearchUse,
        version: config.consentVersion,
        updated_at: new Date().toISOString(),
      });
    },
    [saveConsent],
  );

  const signOut = useCallback(async () => {
    if (config.authMode === 'dev') {
      await AsyncStorage.removeItem(DEV_USER_KEY);
      setUser(null);
      return;
    }
    await fbSignOut(getFirebaseAuth());
  }, []);

  const signInAfterCode = useCallback(async (email: string, password: string) => {
    if (config.authMode === 'dev') {
      const devUser = { uid: `dev:${email}`, email, emailVerified: true };
      await AsyncStorage.setItem(DEV_USER_KEY, JSON.stringify(devUser));
      setUser(devUser);
      return;
    }
    try {
      await signInWithEmailAndPassword(getFirebaseAuth(), email, password);
    } catch (e) {
      throw friendlyAuthError(e);
    }
  }, []);

  const value = useMemo<SessionValue>(
    () => ({
      isLoading,
      consent,
      user,
      acceptConsent,
      updateConsent: acceptConsent,
      withdrawConsent: async () => {
        // Delete everything on the server first, then forget the consent and sign out
        if (user) await api.deleteMyData();
        await saveConsent(null);
        await signOut();
      },
      signIn: async (email, password) => {
        const cleanEmail = email.trim().toLowerCase();
        if (config.authMode === 'dev') {
          if (!/^\S+@\S+\.\S+$/.test(cleanEmail)) throw new Error('That email address is not valid.');
          const devUser = { uid: `dev:${cleanEmail}`, email: cleanEmail, emailVerified: true };
          await AsyncStorage.setItem(DEV_USER_KEY, JSON.stringify(devUser));
          setUser(devUser);
          return;
        }
        try {
          await signInWithEmailAndPassword(getFirebaseAuth(), cleanEmail, password);
        } catch (e) {
          throw friendlyAuthError(e);
        }
      },
      sendCode: async (email, purpose) => {
        const r = await api.sendCode(email.trim().toLowerCase(), purpose);
        return { resendIn: r.resend_in };
      },
      signUp: async (email, code, password) => {
        const cleanEmail = email.trim().toLowerCase();
        const weak = passwordProblem(password, cleanEmail);
        if (weak) throw new Error(weak);
        await api.signupWithCode(cleanEmail, code, password); // account exists only after this
        await signInAfterCode(cleanEmail, password);
      },
      resetPassword: async (email, code, password) => {
        const cleanEmail = email.trim().toLowerCase();
        const weak = passwordProblem(password, cleanEmail);
        if (weak) throw new Error(weak);
        await api.resetWithCode(cleanEmail, code, password);
        await signInAfterCode(cleanEmail, password);
      },
      verifyWithCode: async (code) => {
        if (config.authMode === 'dev' || !user?.email) return;
        await api.verifyWithCode(user.email, code);
        const current = getFirebaseAuth().currentUser;
        if (!current) return;
        try {
          await reload(current);
          await current.getIdToken(true); // new token that says email_verified = true
          setUser({ uid: current.uid, email: current.email, emailVerified: current.emailVerified });
        } catch (e) {
          throw friendlyAuthError(e);
        }
      },
      signOut,
    }),
    [isLoading, consent, user, acceptConsent, saveConsent, signOut, signInAfterCode],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
