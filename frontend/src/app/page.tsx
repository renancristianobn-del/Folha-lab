import { JsonLd } from "@/components/JsonLd";
import { FeaturesAndDemo } from "@/features/landing/FeaturesAndDemo";
import { HeroSection } from "@/features/landing/HeroSection";
import { LandingNavbar } from "@/features/landing/LandingNavbar";
import { OverviewAndSteps } from "@/features/landing/OverviewAndSteps";
import { ScientificTransparencyAndFooter } from "@/features/landing/ScientificTransparencyAndFooter";
import {
  buildOrganizationJsonLd,
  buildSoftwareApplicationJsonLd,
  buildWebSiteJsonLd,
} from "@/lib/seo";

export default function HomePage() {
  return (
    <div className="min-h-screen bg-canvas text-graphite-900">
      <JsonLd
        data={[
          buildOrganizationJsonLd(),
          buildWebSiteJsonLd(),
          buildSoftwareApplicationJsonLd(),
        ]}
      />
      <LandingNavbar />
      <main>
        <HeroSection />
        <OverviewAndSteps />
        <FeaturesAndDemo />
      </main>
      <ScientificTransparencyAndFooter />
    </div>
  );
}
