"""Fill the gaps in Django's own Bangla admin translation. Writes backend/locale_admin/bn/LC_MESSAGES."""
import os, sys, polib
SRC = sys.argv[1]; OUT = sys.argv[2]
Q = str.maketrans({'“': '"', '”': '"', '‘': "'", '’': "'", '…': '...'})
D = {  # English (straight quotes) -> Bangla
 'Please enter the correct %(username)s and password for a staff account. Note that both fields may be case-sensitive.': 'স্টাফ অ্যাকাউন্টের সঠিক %(username)s ও পাসওয়ার্ড দিন। দুটো ঘরেই বড় ও ছোট হাতের অক্ষর আলাদা ধরা হতে পারে।',
 'Addition': 'যোগ', 'Deletion': 'মুছে ফেলা', 'content type': 'কনটেন্টের ধরন',
 'Added {name} "{object}".': '{name} "{object}" যোগ হয়েছে।',
 'Changed {fields} for {name} "{object}".': '{name} "{object}"-এর {fields} বদলানো হয়েছে।',
 'Changed {fields}.': '{fields} বদলানো হয়েছে।',
 'Deleted {name} "{object}".': '{name} "{object}" মুছে ফেলা হয়েছে।',
 'Hold down "Control", or "Command" on a Mac, to select more than one.': 'একাধিক বাছতে "Control" (ম্যাকে "Command") চেপে ধরুন।',
 'The {name} "{obj}" was added successfully.': '{name} "{obj}" সফলভাবে যোগ হয়েছে।',
 'The {name} "{obj}" was changed successfully. You may edit it again below.': '{name} "{obj}" সফলভাবে বদলানো হয়েছে। নিচে আবার সম্পাদনা করতে পারেন।',
 'The {name} "{obj}" was added successfully. You may edit it again below.': '{name} "{obj}" সফলভাবে যোগ হয়েছে। নিচে আবার সম্পাদনা করতে পারেন।',
 'The {name} "{obj}" was changed successfully. You may add another {name} below.': '{name} "{obj}" সফলভাবে বদলানো হয়েছে। নিচে আরেকটি {name} যোগ করতে পারেন।',
 'The {name} "{obj}" was changed successfully.': '{name} "{obj}" সফলভাবে বদলানো হয়েছে।',
 'The %(name)s "%(obj)s" was deleted successfully.': '%(name)s "%(obj)s" সফলভাবে মুছে ফেলা হয়েছে।',
 '%(name)s with ID "%(key)s" doesn\'t exist. Perhaps it was deleted?': '"%(key)s" আইডির %(name)s নেই। হয়তো মুছে ফেলা হয়েছে?',
 'View %s': '%s দেখুন',
 '%(count)s %(name)s was changed successfully.': ['%(count)sটি %(name)s সফলভাবে বদলানো হয়েছে।', '%(count)sটি %(name)s সফলভাবে বদলানো হয়েছে।'],
 '%(total_count)s selected': ['%(total_count)sটি বাছাই করা হয়েছে', 'সব %(total_count)sটি বাছাই করা হয়েছে'],
 '%(class_name)s %(instance)s': '%(class_name)s %(instance)s',
 '%(app)s administration': '%(app)s প্রশাসন',
 'View site': 'সাইট দেখুন',
 'Clear all filters': 'সব ফিল্টার মুছুন',
 'Objects': 'বিষয়গুলো',
 'Are you sure you want to delete the selected %(objects_name)s? All of the following objects and their related items will be deleted:': 'বাছাই করা %(objects_name)s কি সত্যিই মুছে ফেলতে চান? নিচের সবকিছু ও এদের সংশ্লিষ্ট তথ্য মুছে যাবে:',
 'Recent actions': 'সাম্প্রতিক কাজ',
 'You are authenticated as %(username)s, but are not authorized to access this page. Would you like to login to a different account?': 'আপনি %(username)s হিসেবে সাইন ইন করেছেন, কিন্তু এই পাতা দেখার অনুমতি নেই। অন্য অ্যাকাউন্টে সাইন ইন করবেন?',
 'Toggle navigation': 'মেনু দেখান বা লুকান',
 'Start typing to filter...': 'খুঁজতে লিখতে শুরু করুন...',
 'Filter navigation items': 'মেনুতে খুঁজুন',
 'entry': 'এন্ট্রি', 'entries': 'এন্ট্রি',
 "This object doesn't have a change history. It probably wasn't added via this admin site.": 'এর কোনো পরিবর্তনের ইতিহাস নেই। সম্ভবত এটি এই অ্যাডমিন থেকে যোগ করা হয়নি।',
 'Popup closing...': 'পপআপ বন্ধ হচ্ছে...',
 '%(counter)s result': ['%(counter)sটি ফলাফল', '%(counter)sটি ফলাফল'],
 'View selected %(model)s': 'বাছাই করা %(model)s দেখুন',
 # JavaScript (action bar, calendar)
 '%(sel)s of %(cnt)s selected': ['%(cnt)sটির মধ্যে %(sel)sটি বাছাই করা হয়েছে', '%(cnt)sটির মধ্যে %(sel)sটি বাছাই করা হয়েছে'],
 'You have unsaved changes on individual editable fields. If you run an action, your unsaved changes will be lost.': 'কিছু ঘরে বদল এখনো সংরক্ষণ হয়নি। এখন কোনো কাজ চালালে সেগুলো হারিয়ে যাবে।',
 "You have selected an action, but you haven't saved your changes to individual fields yet. Please click OK to save. You'll need to re-run the action.": 'আপনি একটি কাজ বেছেছেন, কিন্তু ঘরের বদলগুলো এখনো সংরক্ষণ হয়নি। সংরক্ষণ করতে OK চাপুন, তারপর কাজটি আবার চালান।',
 "You have selected an action, and you haven't made any changes on individual fields. You're probably looking for the Go button rather than the Save button.": 'আপনি একটি কাজ বেছেছেন, কোনো ঘর বদলাননি। সম্ভবত আপনি Save নয়, Go বোতাম খুঁজছেন।',
 'Choose a Time': 'সময় বেছে নিন', '6 p.m.': 'সন্ধ্যা ৬টা', 'Choose a Date': 'তারিখ বেছে নিন',
 'January': 'জানুয়ারি', 'February': 'ফেব্রুয়ারি', 'March': 'মার্চ', 'April': 'এপ্রিল', 'May': 'মে', 'June': 'জুন',
 'July': 'জুলাই', 'August': 'আগস্ট', 'September': 'সেপ্টেম্বর', 'October': 'অক্টোবর', 'November': 'নভেম্বর', 'December': 'ডিসেম্বর',
 ('one letter Sunday', 'S'): 'র', ('one letter Monday', 'M'): 'সো', ('one letter Tuesday', 'T'): 'ম', ('one letter Wednesday', 'W'): 'বু',
 ('one letter Thursday', 'T'): 'বৃ', ('one letter Friday', 'F'): 'শু', ('one letter Saturday', 'S'): 'শ',
 # Users and passwords
 'Authentication and Authorization': 'ব্যবহারকারী ও অনুমতি',
 'Enter the same password as before, for verification.': 'যাচাইয়ের জন্য একই পাসওয়ার্ড আবার লিখুন।',
 'Please enter a correct %(username)s and password. Note that both fields may be case-sensitive.': 'সঠিক %(username)s ও পাসওয়ার্ড দিন। দুটো ঘরেই বড় ও ছোট হাতের অক্ষর আলাদা ধরা হতে পারে।',
 'Email': 'ইমেইল',
 'The groups this user belongs to. A user will get all permissions granted to each of their groups.': 'এই ব্যবহারকারী যে গ্রুপগুলোর সদস্য। প্রতিটি গ্রুপের সব অনুমতি তিনি পাবেন।',
 'Required. 150 characters or fewer. Letters, digits and @/./+/-/_ only.': 'আবশ্যক। ১৫০ অক্ষর বা কম। শুধু অক্ষর, সংখ্যা ও @/./+/-/_।',
 'This password is too short. It must contain at least %(min_length)d character.': ['পাসওয়ার্ডটি খুব ছোট। কমপক্ষে %(min_length)dটি অক্ষর লাগবে।', 'পাসওয়ার্ডটি খুব ছোট। কমপক্ষে %(min_length)dটি অক্ষর লাগবে।'],
 'Your password must contain at least %(min_length)d character.': ['পাসওয়ার্ডে কমপক্ষে %(min_length)dটি অক্ষর থাকতে হবে।', 'পাসওয়ার্ডে কমপক্ষে %(min_length)dটি অক্ষর থাকতে হবে।'],
 'The password is too similar to the %(verbose_name)s.': 'পাসওয়ার্ডটি %(verbose_name)s-এর সঙ্গে খুব মিলে যায়।',
 "Your password can't be too similar to your other personal information.": 'পাসওয়ার্ড আপনার অন্য ব্যক্তিগত তথ্যের সঙ্গে খুব মিলতে পারবে না।',
 'This password is too common.': 'এই পাসওয়ার্ডটি খুব প্রচলিত।',
 "Your password can't be a commonly used password.": 'প্রচলিত কোনো পাসওয়ার্ড ব্যবহার করা যাবে না।',
 'This password is entirely numeric.': 'পাসওয়ার্ডটি শুধু সংখ্যা দিয়ে তৈরি।',
 "Your password can't be entirely numeric.": 'পাসওয়ার্ড শুধু সংখ্যা দিয়ে হতে পারবে না।',
 'Enter a valid username. This value may contain only English letters, numbers, and @/./+/-/_ characters.': 'সঠিক ইউজারনেম দিন। শুধু ইংরেজি অক্ষর, সংখ্যা ও @/./+/-/_ চলবে।',
 'Enter a valid username. This value may contain only letters, numbers, and @/./+/-/_ characters.': 'সঠিক ইউজারনেম দিন। শুধু অক্ষর, সংখ্যা ও @/./+/-/_ চলবে।',
}
UNITS = [('year', 'বছর'), ('month', 'মাস'), ('week', 'সপ্তাহ'), ('day', 'দিন'), ('hour', 'ঘণ্টা'), ('minute', 'মিনিট')]
EXTRA = [(None, 'Show counts', None, 'সংখ্যা দেখান'), (None, 'Hide counts', None, 'সংখ্যা লুকান'),
         (None, '%(delta)s ago', None, '%(delta)s আগে'), (None, '%(delta)s from now', None, '%(delta)s পরে'),
         (None, ', ', None, ', ')]
for unit, bn in UNITS:  # "3 days, 2 hours ago" in lists and the dashboard
    for ctx in ('naturaltime-past', 'naturaltime-future'):
        EXTRA.append((ctx, f'%(num)d {unit}', f'%(num)d {unit}s', f'%(num)d {bn}'))
    EXTRA.append((None, f'%d {unit}', f'%d {unit}s', f'%d {bn}'))


def key(e): return (e.msgctxt, e.msgid) if e.msgctxt else e.msgid.translate(Q)
for domain, sources in [('django', ['admin/locale/bn/LC_MESSAGES/django.po', 'auth/locale/bn/LC_MESSAGES/django.po']),
                        ('djangojs', ['admin/locale/bn/LC_MESSAGES/djangojs.po'])]:
    out = polib.POFile(); out.metadata = {'Content-Type': 'text/plain; charset=UTF-8', 'Language': 'bn',
                                          'Plural-Forms': 'nplurals=2; plural=(n != 1);', 'MIME-Version': '1.0',
                                          'Content-Transfer-Encoding': '8bit'}
    seen = set(); skipped = []
    for src in sources:
        for e in polib.pofile(os.path.join(SRC, src)).untranslated_entries():
            k = key(e)
            if k not in D or (e.msgctxt, e.msgid) in seen:
                skipped.append(e.msgid[:50]); continue
            seen.add((e.msgctxt, e.msgid)); v = D[k]
            if isinstance(v, str):
                v = v.replace('"', '“', 1).replace('"', '”', 1) if '“' in e.msgid else v
            n = polib.POEntry(msgid=e.msgid, msgctxt=e.msgctxt)
            if e.msgid_plural:
                n.msgid_plural = e.msgid_plural; n.msgstr_plural = {0: v[0], 1: v[1]}
            else:
                n.msgstr = v
            out.append(n)
    if domain == 'django':
        for ctx, msgid, plural, bn in EXTRA:
            if (ctx, msgid) in seen:
                continue
            n = polib.POEntry(msgid=msgid, msgctxt=ctx)
            if plural:
                n.msgid_plural = plural; n.msgstr_plural = {0: bn, 1: bn}
            else:
                n.msgstr = bn
            out.append(n); seen.add((ctx, msgid))
    d = os.path.join(OUT, 'bn', 'LC_MESSAGES'); os.makedirs(d, exist_ok=True)
    out.save(os.path.join(d, domain + '.po')); out.save_as_mofile(os.path.join(d, domain + '.mo'))
    print(domain, len(out), 'added; skipped', len(skipped))
