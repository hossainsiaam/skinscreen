import { Ionicons } from '@expo/vector-icons';
import { Text, View } from 'react-native';

import { PASSWORD_RULES, passwordProblem } from '../lib/password';
import { colors, font, space } from '../theme';

/** Shows the password rules, then what is wrong (or that it is fine) as the user types. */
export function PasswordHint({ password, email }: { password: string; email?: string | null }) {
  const problem = password ? passwordProblem(password, email) : null;
  const ok = !!password && !problem;
  const color = !password ? colors.muted : ok ? colors.success : colors.danger;
  return (
    <View style={{ flexDirection: 'row', gap: space.sm, marginTop: -4, marginBottom: space.md }} testID="password-hint">
      <Ionicons
        name={!password ? 'information-circle-outline' : ok ? 'checkmark-circle' : 'alert-circle'}
        size={16}
        color={color}
        style={{ marginTop: 1 }}
      />
      <Text style={[font.small, { flex: 1, color }]}>{!password ? PASSWORD_RULES : ok ? 'Good password.' : problem}</Text>
    </View>
  );
}
