#!/usr/bin/env python3
"""
apply_burn_patch.py — يضيف ميزة «🔥 حرق رقم عملية» لملف main.py تبعك.

الاستخدام (حط الملف جنب main.py و txid_burn.py):
    python apply_burn_patch.py            # يعدّل main.py بنفس المجلد
    python apply_burn_patch.py path/to/main.py

الأمان:
  • يعمل نسخة احتياطية main.py.bak_burn قبل أي تعديل.
  • كل تعديل مربوط بسطر مرجعي لازم يكون موجود مرة وحدة بالضبط، وإلا يوقف ولا يكتب شي.
  • يفحص إن الملف الناتج سليم (compile) قبل الحفظ.
  • ما بيلمس أي تعديل من تعديلاتك؛ بس بيضيف أسطر.
"""
import pathlib
import shutil
import sys

path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "main.py")

if not path.exists():
    sys.exit(f"❌ ما لقيت الملف: {path}")

with open(path, "r", encoding="utf-8", newline="") as f:
    src = f.read()

if "txid_burn" in src:
    sys.exit("⚠️ الباتش مطبّق مسبقاً (txid_burn موجود بالملف). ما غيّرت شي.")

NL = "\r\n" if "\r\n" in src else "\n"

# ----------------------------------------------------------------------
# الكتلة اللي بتنضاف قبل handle_admin_message_flows
# ----------------------------------------------------------------------
BLOCK = r'''# ============================
# 🔥 حرق أرقام العمليات (txid): قائمة سوداء يديرها الأدمن
# رقم محروق = يُرفض نهائياً عند أي محاولة شحن (Sham / Syriatel / USDT)
# ============================
_BURN_METHODS = {
    "sham": "⚡ Sham Cash",
    "syriatel": "🟢 Syriatel Cash",
    "usdt": "💰 USDT",
    "other": "أخرى",
}
_BURN_TXID_RE = re.compile(r"[A-Za-z0-9_\-.:]{3,128}")
_BURN_REASON_MAX = 100
_BURN_STATE_KEYS = ("admin_burn_step", "admin_burn_txid", "admin_burn_method", "admin_burn_reason")


def _burn_clear(context):
    for k in _BURN_STATE_KEYS:
        context.user_data.pop(k, None)


def _burn_when(ts):
    try:
        local = datetime.fromtimestamp(int(ts), timezone.utc) + timedelta(hours=SYRIA_UTC_OFFSET_HOURS)
        return local.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "-"


def _burn_method_label(code):
    return _BURN_METHODS.get(code, code or "-")


def _burn_menu_view():
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔥 حرق رقم عملية", callback_data="admin_burn_new")],
        [InlineKeyboardButton("🔎 فحص رقم عملية", callback_data="admin_burn_check"),
         InlineKeyboardButton("📋 آخر المحروقة", callback_data="admin_burn_list")],
        [InlineKeyboardButton("⬅️ رجوع للوحة التحكم", callback_data="admin_panel")],
    ])
    text = (
        "🔥 حرق أرقام العمليات\n\n"
        "الرقم المحروق بيُرفض نهائياً عند أي محاولة شحن (Sham / Syriatel / USDT)، حتى لو العملية حقيقية.\n"
        "استخدمه للعمليات اللي دخلت يدوياً أو المشبوهة أو المكررة."
    )
    return text, kb


def _burn_method_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚡ Sham Cash", callback_data="admin_burn_m_sham"),
         InlineKeyboardButton("🟢 Syriatel", callback_data="admin_burn_m_syriatel")],
        [InlineKeyboardButton("💰 USDT", callback_data="admin_burn_m_usdt"),
         InlineKeyboardButton("أخرى", callback_data="admin_burn_m_other")],
        [InlineKeyboardButton("❌ إلغاء", callback_data="admin_burn_no")],
    ])


async def admin_burn_callback(update, context):
    query = update.callback_query
    await query.answer()
    admin_id = query.from_user.id

    if admin_id not in ADMIN_IDS:
        return

    data = query.data or ""
    ud = context.user_data

    if data == "admin_burn_menu":
        _burn_clear(context)
        text, kb = _burn_menu_view()
        await _safe_edit_message(query, text, reply_markup=kb)
        return

    if data in ("admin_burn_new", "admin_burn_check"):
        ud.clear()
        is_new = data == "admin_burn_new"
        ud["admin_burn_step"] = "await_txid" if is_new else "check_txid"
        await query.message.reply_text(
            "🔥 حرق رقم عملية\n\nابعت رقم العملية (txid) اللي بدك تحرقه:" if is_new
            else "🔎 فحص رقم عملية\n\nابعت رقم العملية لأعرفك إذا كان محروقاً أو مستخدماً:",
            reply_markup=cancel_keyboard(),
        )
        return

    if data == "admin_burn_list":
        rows = await asyncio.to_thread(txid_burn.recent, 10)
        back = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data="admin_burn_menu")]])
        if not rows:
            await _safe_edit_message(query, "📋 لا توجد أرقام محروقة بعد.", reply_markup=back)
            return
        lines = ["📋 آخر الأرقام المحروقة:\n"]
        for r in rows:
            line = f"• {r['txid']} | {_burn_method_label(r['method'])} | {_burn_when(r['created_at'])}"
            if r["reason"]:
                line += f"\n   السبب: {r['reason']}"
            lines.append(line)
        await _safe_edit_message(query, "\n".join(lines), reply_markup=back)
        return

    if data == "admin_burn_now":
        if ud.get("admin_burn_step") != "await_burn_choice" or not ud.get("admin_burn_txid"):
            await _safe_edit_message(query, "⌛ انتهت صلاحية هالطلب. ابدأ من جديد.")
            return
        ud["admin_burn_step"] = "await_method"
        await _safe_edit_message(
            query, f"🔥 حرق الرقم:\n{ud['admin_burn_txid']}\n\nاختار طريقة الدفع:",
            reply_markup=_burn_method_keyboard(),
        )
        return

    if data.startswith("admin_burn_m_"):
        method = data[len("admin_burn_m_"):]
        if ud.get("admin_burn_step") != "await_method" or method not in _BURN_METHODS:
            await _safe_edit_message(query, "⌛ انتهت صلاحية هالطلب. ابدأ من جديد.")
            return
        ud["admin_burn_method"] = method
        ud["admin_burn_step"] = "await_reason"
        await _safe_edit_message(query, f"طريقة الدفع: {_burn_method_label(method)}")
        await query.message.reply_text(
            f"📝 اكتب سبب الحرق (حتى {_BURN_REASON_MAX} حرف) أو ابعت - لتخطيه:",
            reply_markup=cancel_keyboard(),
        )
        return

    if data == "admin_burn_ok":
        txid = ud.get("admin_burn_txid")
        if ud.get("admin_burn_step") != "await_confirm" or not txid:
            await _safe_edit_message(query, "⌛ انتهت صلاحية هالطلب. ابدأ من جديد.")
            return
        method = ud.get("admin_burn_method", "")
        reason = ud.get("admin_burn_reason", "")
        _burn_clear(context)

        done = await asyncio.to_thread(txid_burn.burn, txid, method, reason, admin_id)
        if not done:
            await _safe_edit_message(query, f"ℹ️ الرقم {txid} كان محروقاً أصلاً.")
            return

        await _safe_edit_message(query, f"🔥 تم حرق الرقم:\n{txid}")
        await send_alert(
            context.bot,
            "🔥 حرق رقم عملية\n\n"
            f"🔢 الرقم: {txid}\n"
            f"💳 الطريقة: {_burn_method_label(method)}\n"
            f"📝 السبب: {reason or '—'}\n"
            f"👮 الأدمن: {admin_id}"
        )
        return

    if data == "admin_burn_undo":
        txid = ud.get("admin_burn_txid")
        if ud.get("admin_burn_step") != "await_undo" or not txid:
            await _safe_edit_message(query, "⌛ انتهت صلاحية هالطلب. ابدأ من جديد.")
            return
        ud["admin_burn_step"] = "await_undo_confirm"
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ نعم، ألغِ الحرق", callback_data="admin_burn_undook"),
            InlineKeyboardButton("❌ لا", callback_data="admin_burn_no"),
        ]])
        await _safe_edit_message(
            query, f"♻️ إلغاء حرق الرقم؟\n{txid}\n\nبعدها بيرجع يقدر الزبون يستخدمه.", reply_markup=kb
        )
        return

    if data == "admin_burn_undook":
        txid = ud.get("admin_burn_txid")
        if ud.get("admin_burn_step") != "await_undo_confirm" or not txid:
            await _safe_edit_message(query, "⌛ انتهت صلاحية هالطلب. ابدأ من جديد.")
            return
        _burn_clear(context)
        ok = await asyncio.to_thread(txid_burn.unburn, txid)
        if not ok:
            await _safe_edit_message(query, f"ℹ️ الرقم {txid} مو محروق.")
            return
        await _safe_edit_message(query, f"♻️ تم إلغاء حرق الرقم:\n{txid}")
        await send_alert(context.bot, f"♻️ إلغاء حرق رقم عملية\n\n🔢 الرقم: {txid}\n👮 الأدمن: {admin_id}")
        return

    if data == "admin_burn_no":
        _burn_clear(context)
        await _safe_edit_message(query, "❌ تم الإلغاء.")
        return


async def _handle_burn_text(update, context, text):
    """خطوات الإدخال النصي لحرق/فحص رقم عملية. يرجع True دائماً (يستهلك الرسالة)."""
    ud = context.user_data
    step = ud.get("admin_burn_step")
    msg = update.message

    if step in ("await_txid", "check_txid"):
        raw = text.strip().translate(_ARABIC_DIGITS)
        txid = txid_burn.norm(raw)

        if not _BURN_TXID_RE.fullmatch(raw):
            await msg.reply_text(
                "❌ رقم العملية غير صالح (حروف وأرقام بدون فراغات، من 3 لـ 128 خانة). ابعته من جديد:",
                reply_markup=cancel_keyboard(),
            )
            return True

        row = await asyncio.to_thread(txid_burn.get, txid)
        used = await asyncio.to_thread(transaction_already_used, raw)
        used_line = "🧾 مستخدم بشحنة سابقة: " + ("نعم" if used else "لا")
        ud["admin_burn_txid"] = txid

        if row:
            ud["admin_burn_step"] = "await_undo"
            kb = InlineKeyboardMarkup([
                [InlineKeyboardButton("♻️ إلغاء الحرق", callback_data="admin_burn_undo"),
                 InlineKeyboardButton("إغلاق", callback_data="admin_burn_no")],
            ])
            await msg.reply_text(
                f"🔥 الرقم محروق مسبقاً\n\n🔢 {txid}\n"
                f"💳 الطريقة: {_burn_method_label(row['method'])}\n"
                f"📝 السبب: {row['reason'] or '—'}\n"
                f"👮 بواسطة: {row['burned_by'] or 'النظام'}\n"
                f"🕒 {_burn_when(row['created_at'])}\n{used_line}",
                reply_markup=kb,
            )
            return True

        if step == "check_txid":
            ud["admin_burn_step"] = "await_burn_choice"
            kb = InlineKeyboardMarkup([
                [InlineKeyboardButton("🔥 احرقه الآن", callback_data="admin_burn_now"),
                 InlineKeyboardButton("إغلاق", callback_data="admin_burn_no")],
            ])
            await msg.reply_text(f"✅ الرقم غير محروق\n\n🔢 {txid}\n{used_line}", reply_markup=kb)
            return True

        ud["admin_burn_step"] = "await_method"
        await msg.reply_text(
            f"🔥 حرق الرقم:\n{txid}\n{used_line}\n\nاختار طريقة الدفع:",
            reply_markup=_burn_method_keyboard(),
        )
        return True

    if step == "await_reason":
        reason = text.strip()
        if len(reason) > _BURN_REASON_MAX:
            await msg.reply_text(
                f"❌ السبب طويل ({len(reason)} حرف). الحد {_BURN_REASON_MAX}:", reply_markup=cancel_keyboard()
            )
            return True
        ud["admin_burn_reason"] = "" if reason == "-" else reason
        ud["admin_burn_step"] = "await_confirm"
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ تأكيد الحرق", callback_data="admin_burn_ok"),
            InlineKeyboardButton("❌ إلغاء", callback_data="admin_burn_no"),
        ]])
        await msg.reply_text(
            "⚠️ تأكيد الحرق\n\n"
            f"🔢 الرقم: {ud.get('admin_burn_txid')}\n"
            f"💳 الطريقة: {_burn_method_label(ud.get('admin_burn_method'))}\n"
            f"📝 السبب: {ud['admin_burn_reason'] or '—'}\n\n"
            "أي شحنة بهالرقم رح تنرفض نهائياً.",
            reply_markup=kb,
        )
        return True

    if step in ("await_method", "await_confirm", "await_undo", "await_undo_confirm", "await_burn_choice"):
        await msg.reply_text("اضغط الأزرار بالرسالة اللي فوق، أو «تراجع».")
        return True

    _burn_clear(context)
    return True


'''

# ----------------------------------------------------------------------
# التعديلات: (الاسم، السطر المرجعي، البديل). السطر المرجعي لازم يكون مرة وحدة.
# ----------------------------------------------------------------------
EDITS = [
    (
        "استيراد الوحدة",
        "import referral_burn",
        "import referral_burn" + NL + "import txid_burn",
    ),
    (
        "فحص الحرق بخطوة رقم عملية Syriatel/Sham",
        "existing_transaction = transaction_already_used(txid)",
        "if txid_burn.is_burned(txid):" + NL
        + "            _txid_record_fail(user_id)" + NL
        + "            context.user_data.clear()" + NL
        + "            await update.message.reply_text(" + NL
        + '                "❌ رقم العملية هذا مرفوض ولا يمكن استخدامه.\\n"' + NL
        + '                "إذا كنت متأكداً من التحويل، تواصل مع الإدارة.",' + NL
        + "                reply_markup=main_menu(user_id)" + NL
        + "            )" + NL
        + "            return" + NL + NL
        + "        existing_transaction = transaction_already_used(txid)",
    ),
    (
        "فحص الحرق على الرقم القادم من الـ API قبل الاعتماد",
        "result = approve_verified_recharge(",
        "if txid_burn.is_burned(str(payment.transaction_id or txid)):" + NL
        + "            context.user_data.clear()" + NL
        + "            await update.message.reply_text(" + NL
        + '                "❌ رقم العملية هذا مرفوض ولا يمكن استخدامه.\\n"' + NL
        + '                "إذا كنت متأكداً من التحويل، تواصل مع الإدارة.",' + NL
        + "                reply_markup=main_menu(user_id)" + NL
        + "            )" + NL
        + "            return" + NL + NL
        + "        result = approve_verified_recharge(",
    ),
    (
        "فحص الحرق بخطوة هاش USDT",
        'usdt_amount = context.user_data.get("recharge_usdt_amount", 0)',
        "if txid_burn.is_burned(txid):" + NL
        + "            context.user_data.clear()" + NL
        + "            await update.message.reply_text(" + NL
        + '                "❌ هذا الهاش مرفوض ولا يمكن استخدامه.\\n"' + NL
        + '                "إذا كنت متأكداً من التحويل، تواصل مع الإدارة.",' + NL
        + "                reply_markup=main_menu(user_id)" + NL
        + "            )" + NL
        + "            return" + NL + NL
        + '        usdt_amount = context.user_data.get("recharge_usdt_amount", 0)',
    ),
    (
        "زر لوحة الأدمن",
        '[B("🧪 اختبار القنوات", callback_data="admin_ch_menu")],',
        '[B("🧪 اختبار القنوات", callback_data="admin_ch_menu"),' + NL
        + '         B("🔥 حرق رقم عملية", callback_data="admin_burn_menu")],',
    ),
    (
        "كتلة الدوال (قبل handle_admin_message_flows)",
        "async def handle_admin_message_flows(update, context, text):",
        BLOCK.replace("\n", NL) + "async def handle_admin_message_flows(update, context, text):",
    ),
    (
        "ربط خطوات الحرق بمعالج رسائل الأدمن",
        "# ---------- 📞 إدارة أكواد Syriatel ----------",
        "# ---------- 🔥 حرق أرقام العمليات ----------" + NL
        + '    if context.user_data.get("admin_burn_step"):' + NL
        + "        return await _handle_burn_text(update, context, text)" + NL + NL
        + "    # ---------- 📞 إدارة أكواد Syriatel ----------",
    ),
    (
        "إدخال خطوة الحرق بشرط menu_handler",
        'or context.user_data.get("admin_sy_step")):',
        'or context.user_data.get("admin_sy_step") or context.user_data.get("admin_burn_step")):',
    ),
    (
        "تسجيل الـ callback handler",
        'application.add_handler(CallbackQueryHandler(admin_syriatel_callback, pattern="^admin_sy_"))',
        'application.add_handler(CallbackQueryHandler(admin_syriatel_callback, pattern="^admin_sy_"))' + NL
        + '    application.add_handler(CallbackQueryHandler(admin_burn_callback, pattern="^admin_burn_"))',
    ),
    (
        "إنشاء الجدول عند الإقلاع",
        "init_api()",
        "init_api()" + NL + "    txid_burn.init_table()",
    ),
]

# 1) تأكد إن كل سطر مرجعي موجود مرة وحدة بالضبط (قبل أي تعديل)
errors = []
for name, anchor, _repl in EDITS:
    n = src.count(anchor)
    if n != 1:
        errors.append(f"  ✗ {name}: وُجد {n} مرة (المطلوب مرة وحدة)\n    السطر المرجعي: {anchor!r}")

if errors:
    print("❌ ما طبّقت أي تعديل لأن بعض الأسطر المرجعية ما تطابقت:")
    print("\n".join(errors))
    print("\nغالباً عدّلت جزء من الكود بشكل مختلف. ابعتلي الملف الحالي وبعدّل الباتش على نسختك.")
    sys.exit(1)

# 2) طبّق التعديلات
new_src = src
for name, anchor, repl in EDITS:
    new_src = new_src.replace(anchor, repl, 1)

# 3) تأكد إن الناتج سليم قبل الكتابة
try:
    compile(new_src, str(path), "exec")
except SyntaxError as exc:
    sys.exit(f"❌ الملف الناتج فيه خطأ صياغة ({exc}). ما كتبت شي.")

# 4) نسخة احتياطية ثم الكتابة
backup = path.with_name(path.name + ".bak_burn")
shutil.copy2(path, backup)

with open(path, "w", encoding="utf-8", newline="") as f:
    f.write(new_src)

print(f"✅ تم تطبيق {len(EDITS)} تعديل على {path}")
print(f"💾 نسخة احتياطية: {backup}")
print("📌 تأكد إن txid_burn.py موجود جنب main.py، وأعد تشغيل البوت.")
