"use client";
import { createContext, useContext, useEffect, useState } from "react";
import api from '@/utils/axios'
import { useRouter } from "next/navigation";
import { getErrorMessage } from "@/lib/utils";

const AuthContext = createContext();

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  const fetchUser = async () => {
    try {
      const res = await api.get("/api/account/me");
      setUser(res.data);
      return res.data
    } catch (error) {
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  const login = async (data) => {
    await api.post("/api/account/login", data);
    const loggedInUser = await fetchUser();
    const searchParams = new URLSearchParams(window.location.search);
    const redirect = searchParams.get("redirect") 
    if(redirect){
      router.push(redirect);
    } else if(loggedInUser?.is_admin){
      router.push("/admin/dashboard");
    } else {
      router.push("/user/dashboard");
    }
  };

  const demoLogin = async ({ redirectTo } = {}) => {
    await api.post("/api/account/demo-login");
    const loggedInUser = await fetchUser();
    if (redirectTo === null) return loggedInUser;
    const searchParams = new URLSearchParams(window.location.search);
    const redirect = redirectTo || searchParams.get("redirect");
    if (redirect) {
      router.push(redirect);
    } else if (loggedInUser?.is_admin) {
      router.push("/admin/dashboard");
    } else {
      router.push("/user/dashboard");
    }
    return loggedInUser;
  };

  const logout = async () => {
    try {
      await api.post("/api/account/logout");
    } finally {
      setUser(null);
      router.push("/login");
    }
  };

  const register = async (data) => {
    try {
      await api.post("/api/account/register", data);
    } catch (error) {
      throw new Error(getErrorMessage(error, "Registration failed."));
    }
    router.push("/login");
  };

  useEffect(() => {
     if (!user && loading) {
    fetchUser();
  }
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, demoLogin, logout, register }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
