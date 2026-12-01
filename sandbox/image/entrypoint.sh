#!/bin/sh
# Учебный пароль student — из окружения контейнера (выдаёт тренажёр), sshd — только на 127.0.0.1.
set -e
if [ -n "$LESSON_PASSWORD" ]; then
    echo "student:$LESSON_PASSWORD" | chpasswd
fi
# /home — том места ученика (после пересоздания пустой): домашние папки создаём сами
for u in lobby student; do
    if [ ! -d "/home/$u" ]; then
        mkdir -p "/home/$u"
        cp -a /etc/skel/. "/home/$u/"
    fi
    # профиль входа — наш, обновляется с образом (у старых учеников домашняя папка уже есть)
    [ -f "/etc/trainer-skel/$u.bash_profile" ] && cp "/etc/trainer-skel/$u.bash_profile" "/home/$u/.bash_profile"
    chown -R "$u:$u" "/home/$u" 2>/dev/null || true
    chmod 0750 "/home/$u"
done
rm -rf /home/lost+found 2>/dev/null || true
# Сервер lab — этот же контейнер, его ключ меняется с пересборкой образа, а known_hosts lobby лежит в томе /home и
# переживает «Пересоздать сервер»: ssh отказывал «Host key for lab has changed», а шлюз lobby не даёт удалить запись.
# Чистит от имени lobby (не root): .ssh лежит в томе ученика, ярлык там не должен увести root к чужому файлу.
su -s /bin/sh lobby -c 'kh="$HOME/.ssh/known_hosts"; [ -f "$kh" ] || exit 0
    for h in lab 127.0.0.1 localhost; do ssh-keygen -q -R "$h" -f "$kh" >/dev/null 2>&1; done
    rm -f "$kh.old"' || true
mkdir -p /run/sshd
/usr/sbin/sshd
exec sleep infinity
