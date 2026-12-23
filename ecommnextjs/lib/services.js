import api from "@/utils/axios";

export const catalogService = {
  listProducts(params = {}) {
    return api.get("/api/products", { params });
  },
  searchProducts(params = {}) {
    return api.get("/api/products/search", { params });
  },
  getProduct(slug) {
    return api.get(`/api/products/${slug}`);
  },
  listCategories() {
    return api.get("/api/products-category");
  },
};

export const cartService = {
  getCart() {
    return api.get("/api/carts");
  },
  addItem(productId, quantity = 1) {
    return api.post("/api/carts/add", { product_id: productId, quantity });
  },
  increase(productId) {
    return api.patch(`/api/carts/increase/${productId}`);
  },
  decrease(productId) {
    return api.patch(`/api/carts/decrease/${productId}`);
  },
  remove(itemId) {
    return api.delete(`/api/carts/delete/${itemId}`);
  },
};

export const accountService = {
  requestVerificationEmail() {
    return api.post("/api/account/send-verification-email");
  },
  verifyEmail(token) {
    return api.get("/api/account/verify-email", { params: { token } });
  },
  requestPasswordReset(email) {
    return api.post("/api/account/send-password-reset-email", { email });
  },
  resetPassword(token, newPassword) {
    return api.post("/api/account/verify-password-reset-token", {
      token,
      new_password: newPassword,
    });
  },
  changePassword(oldPassword, newPassword) {
    return api.post("/api/account/change-password", {
      old_password: oldPassword,
      new_password: newPassword,
    });
  },
};

export const addressService = {
  list() {
    return api.get("/api/shippings/addresses");
  },
  get(id) {
    return api.get(`/api/shippings/addresses/${id}`);
  },
  create(data) {
    return api.post("/api/shippings/addresses", data);
  },
  update(id, data) {
    return api.patch(`/api/shippings/addresses/${id}`, data);
  },
  remove(id) {
    return api.delete(`/api/shippings/addresses/${id}`);
  },
};

export const orderService = {
  checkout(data) {
    return api.post("/api/orders/checkout", data);
  },
  listMine() {
    return api.get("/api/orders");
  },
  getMine(id) {
    return api.get(`/api/orders/${id}`);
  },
  cancel(id) {
    return api.patch(`/api/orders/cancel/${id}`);
  },
  listAdmin(params = {}) {
    return api.get("/api/orders/admin/all", { params });
  },
};

export const paymentService = {
  listMine() {
    return api.get("/api/payments");
  },
};

export const adminProductService = {
  create(payload) {
    return api.post("/api/products", payload);
  },
  update(productId, payload) {
    return api.patch(`/api/products/${productId}`, payload);
  },
  remove(productId) {
    return api.delete(`/api/products/${productId}`);
  },
};

export const adminCategoryService = {
  create(data) {
    return api.post("/api/products-category", data);
  },
  remove(categoryId) {
    return api.delete(`/api/products-category/${categoryId}`);
  },
};

export const shippingService = {
  updateStatus(orderId, status) {
    return api.patch(`/api/shippings/status/${orderId}`, { status });
  },
};
