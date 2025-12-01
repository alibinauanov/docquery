import NextAuth from "next-auth";

declare module "next-auth" {
  interface Session {
    appJwt?: string;
    user?: {
      name?: string | null;
      email?: string | null;
      image?: string | null;
      id?: string;
    };
  }

  interface User {
    id?: string;
  }
}

declare module "next-auth/jwt" {
  interface JWT {
    appJwt?: string;
  }
}
