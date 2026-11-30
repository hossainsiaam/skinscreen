/**
 * SkinScreen design tokens.
 *
 * Palette: a deep lagoon teal for actions, a skin toned sand for the
 * "camera frame" surfaces, cool mist for the page. Coral and amber are kept for
 * warnings only, so they always mean something.
 *
 * Type: Bricolage Grotesque for headings (characterful, a little condensed),
 * Figtree for everything people read (open, friendly, very legible on phones).
 */

export const colors = {
  primary: '#0E6B63', // lagoon: buttons, links, selected states
  primaryDark: '#0A4F49',
  primarySoft: '#E1EFEC',
  sand: '#F2E4D8', // skin toned surface for the scan frame and hero areas
  sandDeep: '#C99A78', // frame corners and small marks on sand
  ink: '#18262B',
  accent: '#2D5BD3',
  bg: '#F4F6F5', // mist
  card: '#FFFFFF',
  text: '#18262B',
  muted: '#5E6E73',
  border: '#DFE5E3',
  danger: '#B93A27',
  dangerSoft: '#FCECE8',
  warning: '#94600A',
  warningSoft: '#FBF1DC',
  info: '#2D5BD3',
  infoSoft: '#ECF1FC',
  success: '#0E6B4A',
  successSoft: '#E4F3EC',
};

export const fonts = {
  display: 'BricolageGrotesque_700Bold',
  displayMedium: 'BricolageGrotesque_600SemiBold',
  body: 'Figtree_400Regular',
  bodyMedium: 'Figtree_500Medium',
  bodySemi: 'Figtree_600SemiBold',
  bodyBold: 'Figtree_700Bold',
};

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 };
export const radius = { sm: 10, md: 14, lg: 20, pill: 999 };

// Type scale: 13 / 15 / 18 / 23 / 30 (about 1.25 steps), headings set tight, body set open.
export const font = {
  h1: { fontFamily: fonts.display, fontSize: 30, lineHeight: 35, letterSpacing: -0.6, color: colors.text },
  h2: { fontFamily: fonts.display, fontSize: 23, lineHeight: 28, letterSpacing: -0.4, color: colors.text },
  h3: { fontFamily: fonts.displayMedium, fontSize: 18, lineHeight: 23, letterSpacing: -0.2, color: colors.text },
  body: { fontFamily: fonts.body, fontSize: 15, lineHeight: 22, color: colors.text },
  small: { fontFamily: fonts.body, fontSize: 13, lineHeight: 18, color: colors.muted },
};
