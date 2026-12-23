import ProtectedRoute from "@/components/ProtectedRoute";
import Sidebar from "@/components/user/Sidebar";
export default function UserLayout({ children }) {
  return (
    <ProtectedRoute>
      <div className="min-h-[calc(100vh-6rem)] md:flex">
        <Sidebar />
        <section className="flex-1 bg-slate-50" aria-label="Account workspace">
          <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8">
            {children}
          </div>
        </section>
      </div>
    </ProtectedRoute>
  );
}
