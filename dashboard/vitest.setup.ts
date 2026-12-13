import '@testing-library/jest-dom/vitest';

import { toHaveNoViolations } from 'jest-axe';
import { expect } from 'vitest';
expect.extend(toHaveNoViolations);

// Which dashboard an account gets is remembered per sign-in (components/useAudience.ts); tests reuse
// one token with different servers, so each test starts without that memory.
import { beforeEach } from 'vitest';
import { forgetAudiences } from './src/components/useAudience';
beforeEach(() => { forgetAudiences(); });
