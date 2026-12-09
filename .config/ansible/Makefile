HOST_PLAYBOOKS=cascadia.yml zephyr.yml avrora.yml
PLAYBOOKS=playbooks/vpn-local.yml
PLAYBOOKS+=$(HOST_PLAYBOOKS)

setup: .agents/plugins/ansible-vpn
	ansible-galaxy collection install -r requirements.yml -p ./collections

lint: lint-syntax
	ansible-lint

lint-syntax:
	ansible-playbook -i inventory/homelab.yml --syntax-check $(PLAYBOOKS)

clean:
	$(RM) -r ./.agents/plugins/ansible-vpn/

.PHONY: setup lint lint-syntax clean

.agents/plugins/ansible-vpn:
	git clone --depth 1 git@github.com:harrybrwn/ansible-vpn.git /tmp/ansible-vpn || true
	mkdir -p $@
	cp -r /tmp/ansible-vpn/skills $@/
	cp    /tmp/ansible-vpn/.antigravity-plugin/plugin.json $@/
