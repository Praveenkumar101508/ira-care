import React from 'react';
import renderer from 'react-test-renderer';
import { TextInput } from 'react-native';
import { LoginScreen } from '../screens/LoginScreen';

/** A store (release) build talks only to the server it was built for: the "Advanced" care server
 *  field exists in development builds alone (Task G, docs/launch/PLAY_REQUIREMENTS.md). */
const render = () => renderer.create(<LoginScreen defaultBaseUrl="https://care.example.org" onLoggedIn={() => {}} onJoin={() => {}} notice="" />);
const g = globalThis as unknown as { __DEV__: boolean };

afterEach(() => { g.__DEV__ = true; });

test('a release build has no way to change the care server', () => {
  g.__DEV__ = false;
  const r = render();
  expect(r.root.findAll((n) => n.props.testID === 'advanced')).toHaveLength(0);
  expect(r.root.findAllByType(TextInput).map((i) => i.props.testID)).toEqual(['username', 'password']);
});

test('a development build can still point at a test server', () => {
  g.__DEV__ = true;
  const r = render();
  const advanced = r.root.findAll((n) => n.props.testID === 'advanced' && typeof n.props.onPress === 'function')[0];
  renderer.act(() => { advanced.props.onPress(); });
  expect(r.root.findAllByType(TextInput).map((i) => i.props.testID)).toContain('server');
});
