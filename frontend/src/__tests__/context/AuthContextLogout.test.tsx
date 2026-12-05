import { act, render, screen, waitFor, fireEvent } from '@testing-library/react';
import { AuthProvider, useAuth } from '../../context/AuthContext';
import api from '../../services/api';

let capturedErrorHandler: ((error: unknown) => Promise<never>) | null = null;

jest.mock('../../services/api', () => ({
  defaults: { headers: { common: {} as Record<string, string> } },
  interceptors: {
    response: {
      use: jest.fn((_onFulfilled, onRejected) => {
        capturedErrorHandler = onRejected;
        return 1;
      }),
      eject: jest.fn(),
    },
  },
  get: jest.fn(),
  post: jest.fn(),
}));

const TestConsumer = () => {
  const { token, logout } = useAuth();
  return (
    <div>
      <span data-testid="token">{token || 'none'}</span>
      <button onClick={() => logout()}>Logout</button>
    </div>
  );
};

describe('AuthContext server-side logout invalidation', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    capturedErrorHandler = null;
    localStorage.clear();
    window.location.hash = '#/dashboard';
    (api.get as jest.Mock).mockResolvedValue({ data: { id: '1', email: 'qa@example.com' } });
    (api.post as jest.Mock).mockResolvedValue({ data: { msg: 'Successfully logged out' } });
  });

  it('calls /api/v1/auth/logout and clears local auth on logout', async () => {
    localStorage.setItem('token', 'test-jwt-token');
    localStorage.setItem('deployment_mode', 'server');

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByTestId('token')).toHaveTextContent('test-jwt-token'));

    fireEvent.click(screen.getByText('Logout'));

    await waitFor(() => expect(localStorage.getItem('token')).toBeNull());
    expect(api.post).toHaveBeenCalledWith('/api/v1/auth/logout', null, {
      headers: { Authorization: 'Bearer test-jwt-token' },
    });
    expect(localStorage.getItem('deployment_mode')).toBeNull();
    expect(screen.getByTestId('token')).toHaveTextContent('none');
    expect(window.location.hash).toBe('#/login');
  });

  it('clears local auth without calling /logout when 401 or 403 is intercepted', async () => {
    localStorage.setItem('token', 'revoked-jwt-token');

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>
    );

    await waitFor(() => expect(capturedErrorHandler).not.toBeNull());

    await act(async () => {
      await expect(
        capturedErrorHandler!({ response: { status: 401 }, config: { url: '/api/v1/portfolios' } })
      ).rejects.toEqual({ response: { status: 401 }, config: { url: '/api/v1/portfolios' } });
    });

    expect(api.post).not.toHaveBeenCalled();
    expect(localStorage.getItem('token')).toBeNull();
    expect(window.location.hash).toBe('#/login');
  });

  it('clears local auth when token is removed in another tab via storage event', async () => {
    localStorage.setItem('token', 'shared-jwt-token');

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByTestId('token')).toHaveTextContent('shared-jwt-token'));

    act(() => {
      localStorage.removeItem('token');
      window.dispatchEvent(new StorageEvent('storage', { key: 'token', newValue: null }));
    });

    expect(screen.getByTestId('token')).toHaveTextContent('none');
    expect(window.location.hash).toBe('#/login');
  });
});
