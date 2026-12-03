import { Link } from "react-router-dom";
import { Button } from "@/components/ui/Button";

export default function NotFoundPage() {
  return (
    <div className="flex min-h-[50vh] flex-col items-center justify-center text-center">
      <p className="font-display text-6xl font-bold text-civic-200">404</p>
      <h1 className="mt-2 font-display text-2xl font-semibold">This page is not on the map</h1>
      <p className="mt-2 max-w-md text-sm text-muted-foreground">
        The page may have moved, or the record may not be public.
      </p>
      <Link to="/" className="mt-5">
        <Button>Back to home</Button>
      </Link>
    </div>
  );
}
