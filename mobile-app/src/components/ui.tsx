import { Ionicons } from '@expo/vector-icons';
import { type ComponentProps, type ReactNode, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  type TextInputProps,
  TextInput,
  View,
  type ViewStyle,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { colors, font, fonts, radius, space } from '../theme';

type IconName = ComponentProps<typeof Ionicons>['name'];

export function Screen({
  children,
  scroll = true,
  padded = true,
  edges = ['bottom'],
}: {
  children: ReactNode;
  scroll?: boolean;
  padded?: boolean;
  edges?: ('top' | 'bottom' | 'left' | 'right')[];
}) {
  const inner = <View style={[padded && styles.padded, styles.maxWidth]}>{children}</View>;
  return (
    <SafeAreaView style={styles.screen} edges={edges}>
      {scroll ? (
        <ScrollView contentContainerStyle={styles.scrollContent} keyboardShouldPersistTaps="handled">
          {inner}
        </ScrollView>
      ) : (
        inner
      )}
    </SafeAreaView>
  );
}

export function Button({
  title,
  onPress,
  variant = 'primary',
  icon,
  loading,
  disabled,
  style,
  testID,
}: {
  title: string;
  onPress?: () => void;
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  icon?: IconName;
  loading?: boolean;
  disabled?: boolean;
  style?: ViewStyle;
  testID?: string;
}) {
  const v = buttonVariants[variant];
  const isDisabled = disabled || loading;
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityState={{ disabled: !!isDisabled }}
      onPress={onPress}
      disabled={isDisabled}
      style={({ pressed }) => [
        styles.button,
        { backgroundColor: v.bg, borderColor: v.border },
        pressed && { opacity: 0.85 },
        isDisabled && { opacity: 0.5 },
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={v.fg} />
      ) : (
        <View style={styles.row}>
          {icon ? <Ionicons name={icon} size={20} color={v.fg} style={{ marginRight: space.sm }} /> : null}
          <Text style={[styles.buttonText, { color: v.fg }]}>{title}</Text>
        </View>
      )}
    </Pressable>
  );
}

const buttonVariants = {
  primary: { bg: colors.primary, fg: '#fff', border: colors.primary },
  secondary: { bg: colors.primarySoft, fg: colors.primaryDark, border: colors.primarySoft },
  ghost: { bg: 'transparent', fg: colors.primaryDark, border: 'transparent' },
  danger: { bg: colors.dangerSoft, fg: colors.danger, border: colors.dangerSoft },
};

/**
 * The app's mark: the four corners of a camera viewfinder, as if framing a patch of skin.
 * Used on the welcome screen, the home "start a scan" frame and around result photos.
 */
export function Frame({
  children,
  color = colors.sandDeep,
  size = 22,
  thickness = 3,
  style,
}: {
  children?: ReactNode;
  color?: string;
  size?: number;
  thickness?: number;
  style?: ViewStyle;
}) {
  const c = { position: 'absolute' as const, width: size, height: size, borderColor: color };
  const t = thickness;
  const rr = size / 2.4;
  return (
    <View style={[{ padding: t + 6 }, style]}>
      <View style={[c, { top: 0, left: 0, borderTopWidth: t, borderLeftWidth: t, borderTopLeftRadius: rr }]} />
      <View style={[c, { top: 0, right: 0, borderTopWidth: t, borderRightWidth: t, borderTopRightRadius: rr }]} />
      <View style={[c, { bottom: 0, left: 0, borderBottomWidth: t, borderLeftWidth: t, borderBottomLeftRadius: rr }]} />
      <View style={[c, { bottom: 0, right: 0, borderBottomWidth: t, borderRightWidth: t, borderBottomRightRadius: rr }]} />
      {children}
    </View>
  );
}

/** Small logo: a lagoon tile with the viewfinder corners inside */
export function Mark({ size = 56 }: { size?: number }) {
  return (
    <View
      style={{
        width: size,
        height: size,
        borderRadius: size * 0.3,
        backgroundColor: colors.primary,
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      <Frame color={colors.sand} size={size * 0.24} thickness={Math.max(2, size * 0.045)}>
        <View style={{ width: size * 0.22, height: size * 0.22, borderRadius: size, backgroundColor: colors.sandDeep }} />
      </Frame>
    </View>
  );
}

export function Card({ children, style }: { children: ReactNode; style?: ViewStyle }) {
  return <View style={[styles.card, style]}>{children}</View>;
}

export function H1({ children }: { children: ReactNode }) {
  return <Text style={[font.h1, { marginBottom: space.sm }]}>{children}</Text>;
}
export function H2({ children, style }: { children: ReactNode; style?: object }) {
  return <Text style={[font.h2, { marginBottom: space.sm }, style]}>{children}</Text>;
}
export function H3({ children, style }: { children: ReactNode; style?: object }) {
  return <Text style={[font.h3, { marginBottom: space.xs }, style]}>{children}</Text>;
}
export function P({ children, muted, style }: { children: ReactNode; muted?: boolean; style?: object }) {
  return <Text style={[muted ? font.small : font.body, style]}>{children}</Text>;
}

export function Banner({
  tone,
  title,
  children,
  icon,
}: {
  tone: 'danger' | 'warning' | 'info' | 'success';
  title?: string;
  children?: ReactNode;
  icon?: IconName;
}) {
  const t = {
    danger: { bg: colors.dangerSoft, fg: colors.danger, icon: 'alert-circle' as IconName },
    warning: { bg: colors.warningSoft, fg: colors.warning, icon: 'warning' as IconName },
    info: { bg: colors.infoSoft, fg: colors.info, icon: 'information-circle' as IconName },
    success: { bg: colors.successSoft, fg: colors.success, icon: 'checkmark-circle' as IconName },
  }[tone];
  return (
    <View style={[styles.banner, { backgroundColor: t.bg, borderColor: t.fg }]} accessibilityRole="alert">
      <Ionicons name={icon ?? t.icon} size={22} color={t.fg} style={{ marginRight: space.sm, marginTop: 1 }} />
      <View style={{ flex: 1 }}>
        {title ? <Text style={[font.body, { color: t.fg, fontFamily: fonts.bodyBold, marginBottom: 2 }]}>{title}</Text> : null}
        {typeof children === 'string' ? <Text style={[font.body, { color: colors.text }]}>{children}</Text> : children}
      </View>
    </View>
  );
}

export function Checkbox({
  checked,
  onChange,
  label,
  description,
  testID,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  description?: string;
  testID?: string;
}) {
  return (
    <Pressable
      testID={testID}
      accessibilityRole="checkbox"
      accessibilityState={{ checked }}
      onPress={() => onChange(!checked)}
      style={styles.checkRow}
    >
      <View style={[styles.box, checked && { backgroundColor: colors.primary, borderColor: colors.primary }]}>
        {checked ? <Ionicons name="checkmark" size={16} color="#fff" /> : null}
      </View>
      <View style={{ flex: 1 }}>
        <Text style={font.body}>{label}</Text>
        {description ? <Text style={font.small}>{description}</Text> : null}
      </View>
    </Pressable>
  );
}

export function ToggleRow({
  value,
  onChange,
  label,
  description,
  disabled,
}: {
  value: boolean;
  onChange: (v: boolean) => void;
  label: string;
  description?: string;
  disabled?: boolean;
}) {
  return (
    <View style={[styles.checkRow, disabled && { opacity: 0.5 }]}>
      <View style={{ flex: 1, marginRight: space.md }}>
        <Text style={font.body}>{label}</Text>
        {description ? <Text style={font.small}>{description}</Text> : null}
      </View>
      <Switch
        value={value}
        onValueChange={onChange}
        disabled={disabled}
        trackColor={{ true: colors.primary, false: colors.border }}
        thumbColor="#fff"
      />
    </View>
  );
}

export function Chip({ label, selected, onPress }: { label: string; selected?: boolean; onPress?: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected: !!selected }}
      style={[styles.chip, selected && { backgroundColor: colors.primary, borderColor: colors.primary }]}
    >
      <Text style={[font.small, { color: selected ? '#fff' : colors.text, fontFamily: fonts.bodyMedium }]}>{label}</Text>
    </Pressable>
  );
}

export function Field(props: TextInputProps & { label: string }) {
  const { label, style, onFocus, onBlur, ...rest } = props;
  const [focused, setFocused] = useState(false);
  return (
    <View style={{ marginBottom: space.md }}>
      <Text style={[font.small, { marginBottom: 6, color: colors.text, fontFamily: fonts.bodySemi }]}>{label}</Text>
      <TextInput
        placeholderTextColor="#9AA7AB"
        style={[styles.input, focused && styles.inputFocused, style]}
        onFocus={(e) => {
          setFocused(true);
          onFocus?.(e);
        }}
        onBlur={(e) => {
          setFocused(false);
          onBlur?.(e);
        }}
        {...rest}
      />
    </View>
  );
}

export function ProgressBar({ value, color = colors.primary }: { value: number; color?: string }) {
  return (
    <View style={styles.progressTrack}>
      <View style={[styles.progressFill, { width: `${Math.max(0, Math.min(1, value)) * 100}%`, backgroundColor: color }]} />
    </View>
  );
}

export function Bullet({ children, icon = 'ellipse', color = colors.primary }: { children: ReactNode; icon?: IconName; color?: string }) {
  return (
    <View style={[styles.row, { alignItems: 'flex-start', marginBottom: space.sm }]}>
      <Ionicons name={icon} size={icon === 'ellipse' ? 8 : 18} color={color} style={{ marginTop: icon === 'ellipse' ? 7 : 2, marginRight: space.sm }} />
      <Text style={[font.body, { flex: 1 }]}>{children}</Text>
    </View>
  );
}

export function Spacer({ h = space.lg }: { h?: number }) {
  return <View style={{ height: h }} />;
}

export function Loading({ label }: { label?: string }) {
  return (
    <View style={styles.center}>
      <ActivityIndicator size="large" color={colors.primary} />
      {label ? <Text style={[font.small, { marginTop: space.md }]}>{label}</Text> : null}
    </View>
  );
}

export function ErrorView({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <View style={[styles.center, { padding: space.xl }]}>
      <Ionicons name="cloud-offline-outline" size={48} color={colors.muted} />
      <Text style={[font.body, { textAlign: 'center', marginVertical: space.md }]}>{message}</Text>
      {onRetry ? <Button title="Try again" onPress={onRetry} variant="secondary" icon="refresh" /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  scrollContent: { flexGrow: 1 },
  padded: { paddingHorizontal: 20, paddingVertical: space.lg },
  maxWidth: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  row: { flexDirection: 'row', alignItems: 'center' },
  button: {
    minHeight: 54,
    borderRadius: radius.md,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: space.lg,
    marginVertical: space.xs,
  },
  buttonText: { fontSize: 16, fontFamily: fonts.bodySemi, letterSpacing: 0.1 },
  card: {
    backgroundColor: colors.card,
    borderRadius: radius.lg,
    padding: 18,
    borderWidth: StyleSheet.hairlineWidth * 2,
    borderColor: colors.border,
    marginBottom: space.md,
  },
  banner: {
    flexDirection: 'row',
    borderRadius: radius.md,
    padding: 14,
    marginBottom: space.md,
  },
  checkRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, gap: space.md },
  box: {
    width: 24,
    height: 24,
    borderRadius: 7,
    borderWidth: 2,
    borderColor: '#AEBBBE',
    alignItems: 'center',
    justifyContent: 'center',
  },
  chip: {
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.card,
    marginRight: space.sm,
    marginBottom: space.sm,
  },
  input: {
    borderWidth: 1.5,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingHorizontal: 14,
    paddingVertical: 14,
    fontSize: 16,
    fontFamily: fonts.body,
    backgroundColor: colors.card,
    color: colors.text,
  },
  inputFocused: { borderColor: colors.primary },
  progressTrack: { height: 8, borderRadius: radius.pill, backgroundColor: '#E4EAE8', overflow: 'hidden' },
  progressFill: { height: '100%', borderRadius: radius.pill },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: space.lg },
});
