import NextAuth, { NextAuthOptions } from "next-auth";
import GoogleProvider from "next-auth/providers/google";
import CredentialsProvider from "next-auth/providers/credentials";

// Use BACKEND_API_URL for server-side calls (Docker network) or fallback to localhost
const apiBase =
  (typeof window === "undefined" ? process.env.BACKEND_API_URL : process.env.NEXT_PUBLIC_API_URL) ||
  "http://localhost:8000";

const devLoginEnabled = process.env.NEXT_PUBLIC_ENABLE_DEV_LOGIN !== "false";

export const authOptions: NextAuthOptions = {
  providers: [
    GoogleProvider({
      clientId: process.env.GOOGLE_CLIENT_ID || "",
      clientSecret: process.env.GOOGLE_CLIENT_SECRET || "",
    }),
    ...(devLoginEnabled
      ? [
          CredentialsProvider({
            name: "Dev login",
            credentials: {
              email: { label: "Email", type: "email", placeholder: "dev@local" },
              name: { label: "Name", type: "text", placeholder: "Dev User" },
            },
            async authorize(credentials) {
              const email = credentials?.email || "dev@local";
              const name = credentials?.name || "Dev User";
              try {
                const res = await fetch(`${apiBase}/api/auth/dev-login`, {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ email, name }),
                });
                if (!res.ok) return null;
                const appJwt = await res.text();
                return { id: email, email, name, appJwt };
              } catch {
                // Fallback token keeps local dev usable even if backend is down
                return { id: email, email, name, appJwt: "dev-local-token" };
              }
            },
          }),
        ]
      : []),
  ],
  callbacks: {
    async jwt({ token, account, user }) {
      if (account?.id_token) {
        try {
          console.log(`[NextAuth] Exchanging Google token with backend at: ${apiBase}`);
          const res = await fetch(`${apiBase}/api/auth/google`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id_token: account.id_token }),
          });
          console.log(`[NextAuth] Backend response status: ${res.status}`);
          if (res.ok) {
            const appJwt = await res.text();
            token.appJwt = appJwt;
            console.log(`[NextAuth] Successfully got JWT token`);
          } else {
            const errorText = await res.text();
            console.error(`[NextAuth] Failed to exchange token: ${res.status} - ${errorText}`);
          }
        } catch (err) {
          console.error("[NextAuth] Failed to exchange Google token", err);
        }
      }
      if (user && (user as any).appJwt) {
        token.appJwt = (user as any).appJwt;
      }
      return token;
    },
    async session({ session, token }) {
      if (token.sub && session.user) {
        session.user.id = token.sub;
      }
      if (token.appJwt) {
        session.appJwt = token.appJwt as string;
      }
      return session;
    },
  },
  pages: {
    signIn: "/",
  },
};

export default NextAuth(authOptions);
