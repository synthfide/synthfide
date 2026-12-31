import { dispatch } from "./dispatch.mjs";

export default {
  async scheduled(event, env) {
    await dispatch(event.scheduledTime, env.DISPATCH_TOKEN);
  },
};
