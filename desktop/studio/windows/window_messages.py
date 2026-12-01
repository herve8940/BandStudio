"""Deliver one-way state updates on the WebView2 control's owning thread."""


def post(form, payload, stopped):
    from System import Action, InvalidOperationException, ObjectDisposedException
    if stopped() or form is None or not form.IsHandleCreated:
        return

    def deliver():
        if stopped() or form.Disposing or form.IsDisposed:
            return
        control = form.webview
        if control is not None and not control.IsDisposed and not control.Disposing:
            core = control.CoreWebView2
            if core is not None:
                core.PostWebMessageAsJson(payload)

    try:
        form.BeginInvoke(Action(deliver))
    except (ObjectDisposedException, InvalidOperationException):
        # The window may lose its handle between the check and BeginInvoke.
        if not (stopped() or form.Disposing or form.IsDisposed or not form.IsHandleCreated):
            raise
