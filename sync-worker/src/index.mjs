import { createHandler } from "./core.mjs";

const handle = createHandler();

export default {
  fetch(request, env) {
    return handle(request, env);
  },
};
