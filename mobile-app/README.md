# Mobile App (Expo SDK 57, React Native, TypeScript)

Screens follow Figure 2.3.2 of the report:

| Route | Screen |
|---|---|
| splash | Start (app logo while loading) |
| `/welcome` | Welcome / Introduction |
| `/consent` | Consent (required and optional choices) |
| `/sign-in`, `/sign-up`, `/forgot-password` | Login / Sign Up |
| `/` (Home tab) | Home / Dashboard with recent scans and Start Scan |
| `/scan/instructions` | Scanning Instructions, then camera or gallery |
| `/scan/preview` | Image Preview, body area and symptom questions |
| `/scan/quality` | Show Quality Warning / Retake |
| `/scan/analyzing` | AI Analysis |
| `/result/[id]` | Result: class, confidence, Grad-CAM, guidance, alerts, disclaimer |
| `/history` (tab) | Save / History |
| `/settings` (tab), `/about`, `/terms` | Privacy controls, data deletion, model info |

## Run

```
npm install
copy .env.example .env      (edit EXPO_PUBLIC_API_URL)
npx expo start
```

Open the project in **Expo Go** on your phone by scanning the QR code.

## Build an installable APK

```
npm install -g eas-cli
eas login
eas build -p android --profile preview
```

Edit the `env` block of the `preview` profile in `eas.json` first (backend URL and Firebase keys),
because cloud builds do not read your local `.env` file.

## Checks

```
npx tsc --noEmit
npx expo lint
```

Code layout: `src/app/` holds the screens (file based routing), `src/lib/` the API client,
session, image handling and config, `src/components/` shared UI.
