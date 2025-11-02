// App.tsx (top)
import { Topbar, AuthSheet, IntegrationsSheet, type UserLite } from "./auth-ui";
import React, { useState } from "react";

export default function App() {
  const [authOpen, setAuthOpen] = useState(false);
  const [integrationsOpen, setIntegrationsOpen] = useState(false);
  const [user, setUser] = useState<UserLite | null>(null);

  return (
    <div className="min-h-screen w-full bg-[#050810] text-zinc-100">
      {/* replace your current nav with Topbar */}
      <Topbar
        user={user}
        onSignIn={() => setAuthOpen(true)}
        onSignOut={() => setUser(null)}
        onOpenIntegrations={() => setIntegrationsOpen(true)}
      />

      {/* …the rest of your page… */}

      <AuthSheet
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onSuccess={(u) => setUser(u)} // sets demo user
      />
      <IntegrationsSheet
        open={integrationsOpen}
        onClose={() => setIntegrationsOpen(false)}
      />
    </div>
  );
}
