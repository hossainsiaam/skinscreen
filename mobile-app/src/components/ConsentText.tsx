import { Bullet, H3, P, Spacer } from './ui';

/** The consent terms. If you change the meaning, bump consentVersion in lib/config.ts and CONSENT_VERSION on the backend. */
export function ConsentText() {
  return (
    <>
      <H3>What this app does</H3>
      <P>
        You take a photo of your skin. The app analyses it automatically and gives a screening result with a
        confidence score. The result is not a medical diagnosis and can be wrong.
      </P>
      <Spacer h={12} />
      <H3>What we collect</H3>
      <Bullet>Your email address, to create your account.</Bullet>
      <Bullet>The skin photo you send, and your answers about symptoms and body area.</Bullet>
      <Bullet>The result of each scan, so you can see your history.</Bullet>
      <Spacer h={4} />
      <H3>How we protect it</H3>
      <Bullet>Photos travel over an encrypted connection (HTTPS).</Bullet>
      <Bullet>Location and other hidden photo data (EXIF) are removed before anything is stored.</Bullet>
      <Bullet>Your photo is kept only if you turn on photo saving below. Otherwise it is analysed and discarded.</Bullet>
      <Bullet>Only you can see your history. You can delete one scan or all your data at any time in Settings.</Bullet>
      <Spacer h={4} />
      <H3>Important</H3>
      <P>
        Always consult a qualified doctor before starting any treatment. If you have severe symptoms, go to a doctor or
        hospital straight away.
      </P>
    </>
  );
}
