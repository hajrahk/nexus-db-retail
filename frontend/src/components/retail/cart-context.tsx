"use client";

import * as React from "react";
import type { CartItem } from "@/types/retail";

const CART_STORAGE_KEY = "nexus_retail_cart";

interface CartContextValue {
  items: CartItem[];
  totalItems: number;
  subtotal: number;
  addItem: (item: Omit<CartItem, "quantity">, quantity?: number) => void;
  updateQuantity: (productId: number, quantity: number) => void;
  removeItem: (productId: number) => void;
  clearCart: () => void;
}

const CartContext = React.createContext<CartContextValue | null>(null);

export function CartProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = React.useState<CartItem[]>([]);
  const [hydrated, setHydrated] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const raw = typeof window !== "undefined" ? window.localStorage.getItem(CART_STORAGE_KEY) : null;
        if (raw && active) {
          const parsed = JSON.parse(raw) as CartItem[];
          if (Array.isArray(parsed)) setItems(parsed);
        }
      } catch {
        // ignore corrupted storage
      } finally {
        if (active) setHydrated(true);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, []);

  React.useEffect(() => {
    if (!hydrated || typeof window === "undefined") return;
    window.localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(items));
  }, [items, hydrated]);

  const addItem = (item: Omit<CartItem, "quantity">, quantity = 1) => {
    if (quantity < 1) return;
    setItems((prev) => {
      const idx = prev.findIndex((x) => x.product_id === item.product_id);
      if (idx >= 0) {
        return prev.map((x, i) => (i === idx ? { ...x, quantity: x.quantity + quantity } : x));
      }
      return [...prev, { ...item, quantity }];
    });
  };

  const updateQuantity = (productId: number, quantity: number) => {
    if (quantity <= 0) {
      setItems((prev) => prev.filter((x) => x.product_id !== productId));
      return;
    }
    setItems((prev) => prev.map((x) => (x.product_id === productId ? { ...x, quantity } : x)));
  };

  const removeItem = (productId: number) => {
    setItems((prev) => prev.filter((x) => x.product_id !== productId));
  };

  const clearCart = () => setItems([]);

  const totalItems = React.useMemo(() => items.reduce((acc, i) => acc + i.quantity, 0), [items]);
  const subtotal = React.useMemo(
    () => items.reduce((acc, i) => acc + i.unit_price * i.quantity, 0),
    [items]
  );

  return (
    <CartContext.Provider
      value={{ items, totalItems, subtotal, addItem, updateQuantity, removeItem, clearCart }}
    >
      {children}
    </CartContext.Provider>
  );
}

export function useCart(): CartContextValue {
  const ctx = React.useContext(CartContext);
  if (!ctx) throw new Error("useCart must be used inside CartProvider");
  return ctx;
}
