"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { useChatUI } from "@/components/ai/ChatContext";
import { cartService } from "@/lib/services";
import { useToast } from "@/components/providers/ToastProvider";
import { getErrorMessage } from "@/lib/utils";

const WISHLIST_KEY = "nexcart_wishlist_items";
const RECENT_KEY = "nexcart_recently_viewed";

const StorefrontContext = createContext(null);

export function StorefrontProvider({ children }) {
  const { user } = useAuth();
  const { cartVersion, notifyCartUpdated } = useChatUI();
  const toast = useToast();

  const [cart, setCart] = useState({ items: [], total_quantity: 0, total_price: 0 });
  const [cartLoading, setCartLoading] = useState(false);
  const [cartDrawerOpen, setCartDrawerOpen] = useState(false);

  const [wishlist, setWishlist] = useState([]);
  const [wishlistOpen, setWishlistOpen] = useState(false);
  const [recentlyViewed, setRecentlyViewed] = useState([]);

  // Hydrate client-side wishlist & recently viewed safely after mount
  useEffect(() => {
    try {
      const savedWish = JSON.parse(window.localStorage.getItem(WISHLIST_KEY) || "[]");
      if (Array.isArray(savedWish)) setWishlist(savedWish);
      const savedRecent = JSON.parse(window.localStorage.getItem(RECENT_KEY) || "[]");
      if (Array.isArray(savedRecent)) setRecentlyViewed(savedRecent);
    } catch {
      // ignore storage errors
    }
  }, []);

  const refreshCart = useCallback(async () => {
    if (!user) {
      setCart({ items: [], total_quantity: 0, total_price: 0 });
      return null;
    }
    setCartLoading(true);
    try {
      const res = await cartService.getCart();
      const data = res.data || { items: [], total_quantity: 0, total_price: 0 };
      setCart(data);
      return data;
    } catch {
      setCart({ items: [], total_quantity: 0, total_price: 0 });
      return null;
    } finally {
      setCartLoading(false);
    }
  }, [user]);

  useEffect(() => {
    refreshCart();
  }, [refreshCart, cartVersion]);

  const openCartDrawer = useCallback(() => {
    setWishlistOpen(false);
    setCartDrawerOpen(true);
    if (user) refreshCart();
  }, [user, refreshCart]);

  const closeCartDrawer = useCallback(() => setCartDrawerOpen(false), []);

  const toggleWishlist = useCallback(
    (product) => {
      if (!product?.id) return;
      setWishlist((prev) => {
        const exists = prev.some((p) => p.id === product.id);
        const next = exists
          ? prev.filter((p) => p.id !== product.id)
          : [
              {
                id: product.id,
                title: product.title,
                slug: product.slug,
                price: product.price,
                image_url: product.image_url,
                stock_quantity: product.stock_quantity,
                categories: product.categories || [],
              },
              ...prev,
            ].slice(0, 24);
        try {
          window.localStorage.setItem(WISHLIST_KEY, JSON.stringify(next));
        } catch {
          // ignore
        }
        toast.info(exists ? "Removed from saved" : "Saved for later", product.title);
        return next;
      });
    },
    [toast]
  );

  const isWishlisted = useCallback(
    (productId) => wishlist.some((p) => p.id === productId),
    [wishlist]
  );

  const recordViewed = useCallback((product) => {
    if (!product?.id) return;
    setRecentlyViewed((prev) => {
      const filtered = prev.filter((p) => p.id !== product.id);
      const next = [
        {
          id: product.id,
          title: product.title,
          slug: product.slug,
          price: product.price,
          description: product.description || "",
          image_url: product.image_url,
          stock_quantity: product.stock_quantity,
          categories: product.categories || [],
        },
        ...filtered,
      ].slice(0, 8);
      try {
        window.localStorage.setItem(RECENT_KEY, JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
  }, []);

  const quickAddToCart = useCallback(
    async (product, quantity = 1) => {
      await cartService.addItem(product.id, quantity);
      notifyCartUpdated();
      await refreshCart();
      setCartDrawerOpen(true);
      toast.success("Added to bag", `${product.title} is ready in your cart.`);
    },
    [notifyCartUpdated, refreshCart, toast]
  );

  const updateCartItem = useCallback(
    async (action) => {
      try {
        await action();
        notifyCartUpdated();
        await refreshCart();
      } catch (err) {
        toast.error("Could not update bag", getErrorMessage(err));
      }
    },
    [notifyCartUpdated, refreshCart, toast]
  );

  return (
    <StorefrontContext.Provider
      value={{
        cart,
        cartLoading,
        cartDrawerOpen,
        openCartDrawer,
        closeCartDrawer,
        refreshCart,
        quickAddToCart,
        updateCartItem,
        wishlist,
        wishlistOpen,
        setWishlistOpen,
        toggleWishlist,
        isWishlisted,
        recentlyViewed,
        recordViewed,
      }}
    >
      {children}
    </StorefrontContext.Provider>
  );
}

export function useStorefront() {
  const ctx = useContext(StorefrontContext);
  if (!ctx) {
    throw new Error("useStorefront must be used inside StorefrontProvider");
  }
  return ctx;
}
