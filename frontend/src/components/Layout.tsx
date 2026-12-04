import { ReactNode } from "react";
import { Sidebar } from "./Sidebar";

interface LayoutProps {
  children: ReactNode;
}

export const Layout = ({ children }: LayoutProps) => {
  return (
    <div className="h-screen bg-slate-50 flex w-full overflow-hidden">
      <Sidebar />
      <main className="flex-1 h-full overflow-y-auto bg-slate-50 text-slate-900 pt-14 md:pt-0">
        {children}
      </main>
    </div>
  );
};
