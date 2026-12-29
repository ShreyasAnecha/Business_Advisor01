import { redirect } from "next/navigation";

export default function Home() {
  redirect("/dashboard"); // middleware sends signed-out visitors on to /login
}
