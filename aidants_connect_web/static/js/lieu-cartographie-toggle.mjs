import {
  BaseController,
  aidantsConnectApplicationReady,
} from "AidantsConnectApplication";

/**
 * Submits the surrounding form when the cartography visibility toggle changes.
 * Used on the location detail page (espace aidant).
 */
class LieuCartographieToggleController extends BaseController {
  submit() {
    this.element.requestSubmit();
  }
}

aidantsConnectApplicationReady.then((application) =>
  application.register("lieu-cartographie-toggle", LieuCartographieToggleController)
);
