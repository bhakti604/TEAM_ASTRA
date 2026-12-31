import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/citizen",
    name: "प्रतिसाद · PRATISAAD",
    short_name: "प्रतिसाद",
    description: "नांदेड जिल्ह्यासाठी तक्रार निवारण. Grievance redressal for Nanded district.",
    lang: "mr",
    start_url: "/citizen",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#9caf88",
    theme_color: "#9caf88",
    categories: ["government", "utilities"],
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
