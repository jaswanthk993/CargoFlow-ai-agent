import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { ApiError, authApi, getStoredToken, setStoredToken } from '@/lib/api';
import type { User } from '@/types/auth';

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setIsLoading(false);
      return;
    }

    authApi
      .me()
      .then((profile) => {
        setUser(profile);
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          setStoredToken(null);
          queryClient.clear();
        }
        setUser(null);
      })
      .finally(() => {
        setIsLoading(false);
      });
  }, [queryClient]);

  useEffect(() => {
    const onUnauthorized = () => {
      setStoredToken(null);
      queryClient.clear();
      setUser(null);
    };
    window.addEventListener('cargoflow:unauthorized', onUnauthorized);
    return () => window.removeEventListener('cargoflow:unauthorized', onUnauthorized);
  }, [queryClient]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await authApi.login(email, password);
    queryClient.clear();
    setStoredToken(res.access_token);
    setUser(res.user);
  }, [queryClient]);

  const logout = useCallback(async () => {
    try {
      if (getStoredToken()) {
        await authApi.logout();
      }
    } catch {
      // Clear local session even if server token already expired
    } finally {
      setStoredToken(null);
      queryClient.clear();
      setUser(null);
    }
  }, [queryClient]);

  const value = useMemo(
    () => ({ user, isLoading, login, logout }),
    [user, isLoading, login, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside an AuthProvider');
  }
  return ctx;
}
