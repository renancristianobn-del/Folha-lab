import type { SVGProps } from "react";

export function BrandMark(props: SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
      {...props}
    >
      <rect width="36" height="36" rx="10" className="fill-forest-800" />
      <path
        d="M25.5 10.5C18.5 10.5 12.5 14.4 11.2 21.8C10.9 23.4 11.4 24.8 12.6 25.4C13.8 26 15.2 25.7 16.5 25C22.4 22.1 25.5 16.8 25.5 10.5Z"
        className="fill-leaf-500"
      />
      <path
        d="M11.5 26.5C14.2 22.4 17.8 18.7 22.2 15.6"
        stroke="#FFFFFF"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
    </svg>
  );
}
