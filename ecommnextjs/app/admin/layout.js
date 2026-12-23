import ProtectedRoute from "@/components/ProtectedRoute";
import AdminSidebar from "@/components/admin/AdminSidebar";

export const metadata = {
  title: "Admin",
};

export default function AdminLayout({ children }) {
  return (
    <ProtectedRoute adminOnly>
      <div className="min-h-[calc(100vh-6rem)] md:flex">
        <AdminSidebar />
        <section className="flex-1 bg-slate-50" aria-label="Admin workspace">
          <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">{children}</div>
        </section>
      </div>
    </ProtectedRoute>
  );
}
