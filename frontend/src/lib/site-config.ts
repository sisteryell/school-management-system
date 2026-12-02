export const schoolProfile = {
  name: "SHEYN INTERNATIONAL SCHOOL",
  shortName: "SHEYN",
  tagline: "Pursuit of Excellence",
  city: "Jamshedpur",
  address: "Jamshedpur, Jharkhand",
  email: "sheyninternationalkandra@gmail.com",
  phones: ["+91 77829 27179", "+91 97986 07804", "+91 92047 90113"],
  about:
    "SHEYN INTERNATIONAL SCHOOL curriculum deeply rooted in the fertile grounds of knowledge. SHEYN's philosophy grows from knowledge and spreads out like branches in every direction, thus providing shelter to all seeking knowledge. Sheyn builds responsible and capable citizens who soar high to follow their dreams and aspirations.",
} as const;

export const publicNavigation = [
  { href: "/about", label: "About" },
  { href: "/academics", label: "Academics" },
  { href: "/facilities", label: "Facilities" },
  { href: "/admissions", label: "Admissions" },
  { href: "/announcements", label: "News" },
  { href: "/events", label: "Events" },
  { href: "/gallery", label: "Gallery" },
  { href: "/contact", label: "Contact" },
] as const;
