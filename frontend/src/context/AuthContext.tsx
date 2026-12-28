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
  sessionError: string | null;
  wasManualLogout: boolean;
  retrySessionCheck: () => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const [wasManualLogout, setWasManualLogout] = useState<boolean>(false);
  const [checkSeq, setCheckSeq] = useState<number>(0);

  useEffect(() => {
    let cancelled = false;
    const token = getStoredToken();
    if (!token) {
      setSessionError(null);
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    setSessionError(null);
    authApi
      .me()
      .then((profile) => {
        if (!cancelled) {
          setUser(profile);
          setSessionError(null);
        }
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          setStoredToken(null);
          queryClient.clear();
          setUser(null);
          setSessionError(null);
        } else {
          setSessionError(
            err instanceof ApiError
              ? err.message
              : 'Unable to verify your session. Please check backend connectivity and retry.'
          );
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [queryClient, checkSeq]);

  useEffect(() => {
    const onUnauthorized = () => {
      setStoredToken(null);
      queryClient.clear();
      setWasManualLogout(false);
      setUser(null);
      setSessionError(null);
    };
    const onStorage = (event: StorageEvent) => {
      if (event.key === 'cargoflow_access_token' && !event.newValue) {
        queryClient.clear();
        setWasManualLogout(true);
        setUser(null);
        setSessionError(null);
      }
    };
    window.addEventListener('cargoflow:unauthorized', onUnauthorized);
    window.addEventListener('storage', onStorage);
    return () => {
      window.removeEventListener('cargoflow:unauthorized', onUnauthorized);
      window.removeEventListener('storage', onStorage);
    };
  }, [queryClient]);

  const retrySessionCheck = useCallback(() => {
    setCheckSeq((seq) => seq + 1);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await authApi.login(email, password);
    queryClient.clear();
    setStoredToken(res.access_token);
    setSessionError(null);
    setWasManualLogout(false);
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
      setSessionError(null);
      setWasManualLogout(true);
      setUser(null);
    }
  }, [queryClient]);

  const value = useMemo(
    () => ({ user, isLoading, sessionError, wasManualLogout, retrySessionCheck, login, logout }),
    [user, isLoading, sessionError, wasManualLogout, retrySessionCheck, login, logout]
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
