import { LandingNavbar } from "@/features/landing/LandingNavbar";
import { HeroSection } from "@/features/landing/HeroSection";
import { OverviewAndSteps } from "@/features/landing/OverviewAndSteps";
import { FeaturesAndDemo } from "@/features/landing/FeaturesAndDemo";
import { ScientificTransparencyAndFooter } from "@/features/landing/ScientificTransparencyAndFooter";

export default function HomePage() {
  return (
    <div className="flex min-h-screen flex-col">
      <LandingNavbar />
      <main className="flex-1">
        <HeroSection />
        <OverviewAndSteps />
        <FeaturesAndDemo />
        <ScientificTransparencyAndFooter />
      </main>
    </div>
  );
}
