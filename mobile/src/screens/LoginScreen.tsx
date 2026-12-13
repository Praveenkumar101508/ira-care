import React, { useState } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';
import { Text } from '../appearance/Text';
import { ApiError, CareClient } from '../api/client';
import type { Workspace } from '../api/types';
import { BigButton, Card, Muted, Screen , useColors, type Palette } from '../ui';

export interface LoginResult {
  baseUrl: string; accessToken: string; refreshToken: string; username: string;
  workspaces: Workspace[];
}

export function LoginScreen({ defaultBaseUrl, onLoggedIn, onJoin, notice = '' }: { defaultBaseUrl: string; onLoggedIn: (r: LoginResult) => void; onJoin?: () => void; notice?: string }) {
  const colors = useColors();
  const styles = makeStyles(colors);
  const [baseUrl, setBaseUrl] = useState(defaultBaseUrl);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [advanced, setAdvanced] = useState(false);

  const submit = async () => {
    setBusy(true); setError('');
    try {
      const tokens = await CareClient.login(baseUrl.trim().replace(/\/$/, ''), username.trim(), password);
      const client = new CareClient({ baseUrl: baseUrl.trim().replace(/\/$/, ''), accessToken: tokens.access_token, workspaceId: null });
      const list = await client.workspaces();
      onLoggedIn({ baseUrl: baseUrl.trim().replace(/\/$/, ''), accessToken: tokens.access_token,
        refreshToken: tokens.refresh_token, username: username.trim(), workspaces: list.workspaces });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen title="IRA CARE">
      <Card>
        {notice ? <Text style={styles.error} accessibilityRole="alert" testID="signed-out-notice">{notice}</Text> : null}
        <Muted>Sign in with the account your care circle gave you.</Muted>
        <TextInput style={styles.input} placeholder="Username" accessibilityLabel="Username" autoCapitalize="none" autoCorrect={false} spellCheck={false} autoComplete="username" textContentType="username" keyboardType="email-address" value={username} onChangeText={setUsername} testID="username" />
        <TextInput style={styles.input} placeholder="Password" accessibilityLabel="Password" secureTextEntry autoCorrect={false} autoComplete="current-password" textContentType="password" value={password} onChangeText={setPassword} testID="password" />
        {error ? <Text style={styles.error}>{error}</Text> : null}
        <BigButton label={busy ? 'Signing in…' : 'Sign in'} onPress={submit} disabled={busy || !username || !password} testID="sign-in" />
        {onJoin ? <BigButton label="I have an invitation link" color={colors.muted} onPress={onJoin} testID="open-join" /> : null}
        {/* The care server address can be changed only in a development build; a store build always
            talks to the server it was built for (docs/launch/PLAY_REQUIREMENTS.md). */}
        {__DEV__ ? <Text onPress={() => setAdvanced((v) => !v)} accessibilityRole="button" accessibilityLabel="Advanced" style={{ color: colors.muted, marginTop: 12 }} testID="advanced">Advanced</Text> : null}
        {__DEV__ && advanced ? <TextInput style={styles.input} placeholder="Care server" accessibilityLabel="Care server" autoCapitalize="none" autoCorrect={false} spellCheck={false} keyboardType="url" value={baseUrl} onChangeText={setBaseUrl} testID="server" /> : null}
      </Card>
      <View style={{ height: 8 }} />
      <Muted>Family see alerts and summaries. Conversations stay private unless the person agrees.</Muted>
    </Screen>
  );
}

const makeStyles = (colors: Palette) => StyleSheet.create({
  input: { borderWidth: 1, borderColor: colors.border, borderRadius: 10, padding: 12, fontSize: 16, marginTop: 10, color: colors.text },
  error: { color: colors.sos, marginTop: 8 },
});
