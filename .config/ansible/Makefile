HOST_PLAYBOOKS=cascadia.yml zephyr.yml avrora.yml
PLAYBOOKS=playbooks/vpn-local.yml
PLAYBOOKS+=$(HOST_PLAYBOOKS)

setup:
	ansible-galaxy collection install -r requirements.yml -p ./collections

lint: lint-syntax
	ansible-lint

lint-syntax:
	ansible-playbook -i inventory/homelab.yml --syntax-check $(PLAYBOOKS)

.PHONY: setup lint lint-syntax
