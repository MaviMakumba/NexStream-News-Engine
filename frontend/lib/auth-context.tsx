"use client";

// Oturum durumu — kimlik artık HttpOnly `nxs_session` cookie'sinde taşınır
// (backend set eder, JS değerini hiç göremez). localStorage sadece kullanıcı
// nesnesinin bir ÖNBELLEĞİ: ilk boyamada "misafir" flaş'ı görülmeden önceki
// oturumu göstermek için. Doğruluk kaynağı her zaman /auth/me — arka planda
// çağrılır, cookie geçersizse oturum otomatik kapatılır.

import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useState } from "react";
import { ApiError, fetchMe, apiLogout } from "./api";
import type { User } from "./types";

// SSR'da useLayoutEffect "does nothing on server" uyarısı verir — client'ta
// layout effect (paint ÖNCESİ senkron), server'da normal effect (no-op) kullan.
const useIsomorphicLayoutEffect = typeof window !== "undefined" ? useLayoutEffect : useEffect;

interface AuthCtx {
  user: User | null;
  isLoading: boolean;
  /** Kullanıcı bu sekmede bilerek çıkış yaptı (süresi dolan oturumdan ayırmak için). */
  signedOut: boolean;
  login: (user: User) => void;
  logout: () => Promise<void>;
  /** Kullanıcı bilgisini backend'den yeniden çeker (tier/rol değişimi sonrası). */
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthCtx>({
  user: null, isLoading: true, signedOut: false,
  login: () => {}, logout: async () => {},
  refreshUser: async () => {},
});

const USER_KEY = "nxt_user";
const SEARCH_HISTORY_KEY = "nxt_search_history";

function persistUser(user: User) {
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  // SSR ile eşleşmesi için ilk render hep null (guest) — hydration mismatch
  // riski almadan localStorage'daki önbellek hemen aşağıdaki layout effect'te,
  // tarayıcı boyamadan (paint) ÖNCE senkron uygulanır.
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [signedOut, setSignedOut] = useState(false);

  // Oturumu YALNIZ 401 düşürür: ağ kesintisi, 429 ya da deploy sırasındaki 502
  // kullanıcıyı çıkış yapmış göstermemeli.
  const syncSession = useCallback(async () => {
    try {
      const fresh = await fetchMe();
      setUser(fresh); persistUser(fresh);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        localStorage.removeItem(USER_KEY);
        setUser(null);
      }
    }
  }, []);

  useIsomorphicLayoutEffect(() => {
    let hasCache = false;
    try {
      const cached = localStorage.getItem(USER_KEY);
      if (cached) { setUser(JSON.parse(cached)); hasCache = true; }
    } catch {}
    // Önbellek yoksa "misafir" kararı sunucu cevabını bekler; yoksa geçerli çerezi
    // olan kullanıcı korumalı sayfadan girişe atılıyordu.
    if (hasCache) setIsLoading(false);
    syncSession().finally(() => setIsLoading(false));
  }, [syncSession]);

  // Başka sekmede çıkış/giriş yapılınca bu sekme de güncellensin.
  useEffect(() => {
    function onStorage(e: StorageEvent) {
      if (e.key === USER_KEY) syncSession();
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [syncSession]);

  // bfcache (back-forward cache) düzeltmesi: tarayıcı geri/ileri tuşuyla bu
  // sayfaya dönerse, sayfa yeniden mount OLMADAN önceki JS durumu dondurulup
  // aynen geri getiriliyor — yani logout() sonrası `user`'ı null yapıp
  // localStorage'ı temizlesek bile, kullanıcı çıkış yapıp başka bir sayfaya
  // gidip GERİ tuşuna basınca bfcache eski (giriş yapılmış) React durumunu
  // aynen gösteriyordu; mount effect'i tekrar çalışmadığı için `/auth/me`
  // hiç yeniden sorulmuyordu (18 Ağu 2026'da kullanıcı bulgusu). Gerçek bir
  // yetki açığı değil — çerez sunucuda zaten geçersiz, herhangi bir API isteği
  // 401 alır — ama kullanıcıya YANLIŞ ŞEKİLDE hâlâ giriş yapılmış gösteriyordu.
  // `pageshow`'un `persisted` bayrağı tam bu durumu (bfcache restore) yakalar.
  useEffect(() => {
    function handlePageShow(event: PageTransitionEvent) {
      if (event.persisted) syncSession();
    }
    window.addEventListener("pageshow", handlePageShow);
    return () => window.removeEventListener("pageshow", handlePageShow);
  }, [syncSession]);

  const login = (user: User) => {
    persistUser(user);
    setUser(user);
    setSignedOut(false);
  };

  const logout = async () => {
    await apiLogout().catch(() => {});
    localStorage.removeItem(USER_KEY);
    localStorage.removeItem(SEARCH_HISTORY_KEY); // ortak cihazda sonraki kişi görmesin
    setSignedOut(true);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, isLoading, signedOut, login, logout, refreshUser: syncSession }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
