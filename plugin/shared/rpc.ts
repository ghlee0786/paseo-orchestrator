import { defineRpc } from "@getpaseo/plugin";
import { z } from "zod";

const role = z.string().regex(/^(0[1-9]|1[0-3])$/);
const channel = z.enum(["playlist","invest","curation3d","instashop"]).optional();
const request = z.discriminatedUnion("op", [
  z.object({op: z.literal("state")}),
  z.object({op: z.literal("open"), role, channel}),
  z.object({op: z.literal("send"), role, channel, mode:z.enum(["direct","chief","assign"]),
    id:z.string().regex(/^[a-f0-9]{32}$/), text:z.string().min(1).max(3200),
    confirm:role.optional(), departments:z.array(role).max(12).optional()})
]);
export const dashboard = defineRpc({
  name: "playlist.dashboard",
  input: request,
  output: z.object({data:z.string().max(1500000)})
});
export type Request = z.infer<typeof request>;
